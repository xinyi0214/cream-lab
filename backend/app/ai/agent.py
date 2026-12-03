"""AI 理解层的编排。一句话进，动作与回复出，动作的执行仍然交给 cart 服务。

这里补的是第三道闸之前的守门：白名单过滤与商品存在性校验。
规格枚举与金额计算不在这里做，那是 guard 与 cart 的活，只做一次。
"""

import logging
from difflib import SequenceMatcher

from app.ai import fallback, llm, prompts, tools
from app.schemas import CartIssue, CartRequest, ChatRequest, ChatResult, Focus
from app.services import cart as cart_service
from app.services import menu as menu_service

logger = logging.getLogger(__name__)

# 前端说带全部历史，这里只留一道防超窗的上限，正常对话碰不到
HISTORY_LIMIT = 50

FIELDS = {
    "add_item": ("item_id", "qty", "spec"),
    "set_qty": ("key", "item_id", "qty"),
    "remove_item": ("key", "item_id"),
    "clear_cart": (),
    "checkout": (),
}


def _closest(name: str):
    """菜单里最接近的一个。找不到就给 None，不硬凑。"""
    best, score = None, 0.0
    for item in menu_service.get_items():
        ratio = SequenceMatcher(None, name, item.name).ratio()
        if ratio > score:
            best, score = item, ratio
    return best if score >= 0.4 else None


def _resolve_item(raw: str):
    """模型偶尔给中文名而不是 id，两种都认，但都必须在菜单里。"""
    item = menu_service.get_item(raw)
    if item is not None:
        return item
    for candidate in menu_service.get_items():
        if candidate.name == raw:
            return candidate
    return None


def _clean_spec(raw) -> dict[str, list[str]] | None:
    """规格必须是字符串到字符串数组。模型偶尔给单值或嵌套，这里摊平。"""
    if not isinstance(raw, dict):
        return None
    spec: dict[str, list[str]] = {}
    for key, value in raw.items():
        if isinstance(value, str):
            spec[str(key)] = [value]
        elif isinstance(value, list):
            spec[str(key)] = [str(entry) for entry in value if isinstance(entry, str)]
    return spec or None


def _normalize(raw: list[dict]) -> tuple[list[dict], list[CartIssue]]:
    """白名单过滤加商品校验。不合规的丢掉并说明原因，不影响其它动作。"""
    actions: list[dict] = []
    issues: list[CartIssue] = []

    for index, row in enumerate(raw):
        if not isinstance(row, dict):
            continue
        kind = row.get("type") or row.get("name")
        if kind not in tools.TOOL_NAMES:
            issues.append(CartIssue(index=index, type=str(kind or "unknown"), message=f"白名单外的动作 {kind}，已丢弃"))
            continue

        action: dict = {"type": kind}
        for field in FIELDS[kind]:
            if row.get(field) is not None:
                action[field] = row[field]

        if kind == "add_item":
            item = _resolve_item(str(action.get("item_id") or ""))
            if item is None:
                guess = _closest(str(action.get("item_id") or ""))
                message = f"菜单里没有 {action.get('item_id')}"
                if guess is not None:
                    message += f"，最近的是 {guess.name}"
                issues.append(CartIssue(index=index, type=kind, message=message))
                continue
            action["item_id"] = item.id
            if not isinstance(action.get("qty"), int) or action["qty"] < 1:
                action["qty"] = 1
            spec = _clean_spec(action.get("spec"))
            if spec is None:
                action.pop("spec", None)
            else:
                action["spec"] = spec

        actions.append(action)

    return actions, issues


def _default_reply(actions: list[dict]) -> str:
    """模型偶尔只给动作不给话，这里补一句，避免气泡是空的。"""
    kinds = {action["type"] for action in actions}
    if "checkout" in kinds:
        return "好，这就给你结账。"
    if "add_item" in kinds:
        return "好，给你加上了。"
    if "clear_cart" in kinds:
        return "清空了。"
    if kinds & {"set_qty", "remove_item"}:
        return "改好了。"
    return "嗯，我在听。"


# 模型声称已经做完的动作词。它说「加了」却没给 tool_call，等于骗人，比说错更严重。
# 「再加」这种预测式说法也算，模型真机上就爱说「冰美式再加1杯」然后什么也不做。
CLAIM_DONE = ("加了", "加好了", "再加", "再添", "给你加", "帮你加", "去掉了", "删掉了", "改好了", "清空了", "结完账")


def _claims_done(text: str) -> bool:
    """是不是在声称已经办完了。

    以问号或「吗」结尾的一律不算，「要不要再加一份？」是正常的反问，不能改口。
    """
    stripped = text.rstrip()
    if not stripped or stripped.endswith(("？", "?", "吗", "呢")):
        return False
    return any(word in stripped for word in CLAIM_DONE)


def _action_item(action: dict):
    """动作指的是哪个商品。删单后行已经不在了，从指纹前缀把 id 捞回来。"""
    item_id = action.get("item_id")
    if not item_id and action.get("key"):
        item_id = str(action["key"]).split("|")[0]
    return menu_service.get_item(item_id) if item_id else None


def _describe(actions: list[dict], cart_after) -> str:
    """按动作生成一句带商品名的话。"""
    parts: list[str] = []
    for action in actions:
        kind = action.get("type")
        item = _action_item(action)
        name = item.name if item else ""
        unit = item.unit if item else "份"
        if kind == "add_item" and item:
            parts.append(f"{name}加了{action.get('qty') or 1}{unit}")
        elif kind == "set_qty":
            line = next((row for row in cart_after if row.key == action.get("key")), None)
            if line is not None:
                parts.append(f"{line.name}改成{line.qty}{line.unit}")
            elif item is not None:
                parts.append(f"{name}改好了")
        elif kind == "remove_item" and item:
            parts.append(f"{name}去掉了")
        elif kind == "clear_cart":
            parts.append("购物车清空了")
    return "，".join(parts) + "。" if parts else ""


def _speak_with_names(reply: str, actions: list[dict], cart_after) -> str:
    """话术里必须点出动了哪个商品。模型不肯说，服务端替它说。

    这句话不只是礼貌问题，它是下一轮指代的锚点。真机跑下来模型在 function calling
    模式下稳定输出「好，给你加上了」，提示词加了硬性要求也照旧，所以这里不靠概率。
    """
    if not actions:
        return reply
    names = {item.name for item in map(_action_item, actions) if item is not None}
    if not names or any(name in reply for name in names):
        return reply
    return _describe(actions, cart_after) or reply


def _summary(result) -> str:
    """动作摘要，服务端生成，金额只从这里出。"""
    if not result.cart:
        return "购物车是空的。"
    parts = [f"{line.name}×{line.qty}" for line in result.cart]
    return "、".join(parts) + f"，共 {result.totals.count} 件 ¥{result.totals.total:.2f}"


def _mentioned(text: str):
    """回复里最后提到的商品。推荐场景下焦点从这句话里捞。

    只取最靠后的一处，同一位置取名字更长的，否则「拿铁」会把「抹茶拿铁」抢走。
    """
    hits: list[tuple[int, int, object]] = []
    for item in menu_service.get_items():
        at = text.rfind(item.name)
        if at >= 0:
            hits.append((at, len(item.name), item))
    if not hits:
        return None
    hits.sort(key=lambda row: (row[0], row[1]))
    return hits[-1][2]


def _next_focus(prev: Focus | None, actions: list[dict], cart_after, reply: str) -> Focus | None:
    """算这一轮结束时注意力停在哪。

    倒着看动作，最后一个动作就是最新意图。没有动作时才去看话里提到了谁，
    因为「推荐了 A 和 B、顾客说再要那个」这种指代，锚点在助手的嘴上而不是手上。
    """
    for action in reversed(actions):
        kind = action.get("type")
        if kind == "clear_cart":
            return Focus()
        if kind == "add_item":
            rows = [line for line in cart_after if line.item_id == action.get("item_id")]
            if rows:
                line = rows[-1]
                return Focus(item_id=line.item_id, key=line.key, qty=action.get("qty") or 1)
        elif kind in ("set_qty", "remove_item"):
            key = action.get("key")
            alive = next((line for line in cart_after if key and line.key == key), None)
            if alive is not None:
                return Focus(item_id=alive.item_id, key=alive.key, qty=alive.qty)
            if key:
                # 行被删了，指纹还留着，当作「上次说过的那样东西」传给下一轮
                return Focus(item_id=key.split("|")[0], key=key)
            item_id = action.get("item_id")
            alive = next((line for line in cart_after if item_id and line.item_id == item_id), None)
            if alive is not None:
                return Focus(item_id=alive.item_id, key=alive.key, qty=alive.qty)

    hit = _mentioned(reply)
    if hit is not None:
        row = next((line for line in cart_after if line.item_id == hit.id), None)
        return Focus(item_id=hit.id, key=row.key if row else None, qty=row.qty if row else None)

    # 这一轮什么也没提，别把上一轮的锚点吃掉，否则连着聊两句就丢了
    return prev


def handle(request: ChatRequest) -> ChatResult:
    message = (request.message or "").strip()
    if not message:
        empty = cart_service.execute(CartRequest(cart=request.cart, actions=[]))
        return ChatResult(
            reply="你想吃点什么？",
            summary=_summary(empty),
            cart=empty.cart,
            totals=empty.totals,
            focus=request.focus,
        )

    snapshot = cart_service.execute(CartRequest(cart=request.cart, actions=[]))

    degraded = False
    raw_actions: list[dict] = []
    text = ""
    model_name = ""

    try:
        messages = [{"role": "system", "content": prompts.build_system_prompt(snapshot.cart, request.focus)}]
        for turn in request.history[-HISTORY_LIMIT:]:
            messages.append({"role": turn.role, "content": turn.content})
        messages.append({"role": "user", "content": message})

        reply = llm.chat(messages, tools.TOOLS)
        model_name = reply.model
        raw_actions, text = tools.parse(reply)
        logger.info(
            "chat ok model=%s actions=%d usage=%s",
            reply.model,
            len(raw_actions),
            reply.usage.get("total_tokens", 0),
        )
    except llm.LLMError as exc:
        logger.warning("chat degraded: %s", exc)
        degraded = True
        raw_actions, text = fallback.parse(message, snapshot.cart, request.focus)

    actions, issues = _normalize(raw_actions)

    # 说了动作却没给 tool_call，购物车没动但话已经说出去了，顾客会以为点上了。
    # 先用规则引擎补一次，补不出来就把这句假话换掉，不许把「加了」这种话直接送到顾客眼前。
    if not actions and not degraded and _claims_done(text):
        retry_actions, _ = fallback.parse(message, snapshot.cart, request.focus)
        retry_clean, retry_issues = _normalize(retry_actions)
        if retry_clean:
            logger.warning("模型声称已处理但没有 tool_call，规则引擎补上：%s", retry_clean)
            actions, issues = retry_clean, retry_issues
        else:
            logger.warning("模型声称已处理但无动作，规则引擎也补不出来，改口")
            text = "这句我有点没把握，你是想加一份，还是想改点什么？"

    result = cart_service.execute(CartRequest(cart=request.cart, actions=actions))
    spoken = _speak_with_names(text or _default_reply(actions), actions, result.cart)

    return ChatResult(
        reply=spoken,
        summary=_summary(result),
        actions=actions,
        cart=result.cart,
        totals=result.totals,
        rejected=issues + result.rejected,
        warnings=result.warnings,
        checkout=result.checkout,
        degraded=degraded,
        model=model_name,
        focus=_next_focus(request.focus, actions, result.cart, spoken),
    )
