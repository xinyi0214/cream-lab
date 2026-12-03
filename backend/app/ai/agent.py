"""AI 理解层的编排。一句话进，动作与回复出，动作的执行仍然交给 cart 服务。

这里补的是第三道闸之前的守门：白名单过滤与商品存在性校验。
规格枚举与金额计算不在这里做，那是 guard 与 cart 的活，只做一次。
"""

import logging
from difflib import SequenceMatcher

from app.ai import fallback, llm, prompts, tools
from app.schemas import CartIssue, CartRequest, ChatRequest, ChatResult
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


def _summary(result) -> str:
    """动作摘要，服务端生成，金额只从这里出。"""
    if not result.cart:
        return "购物车是空的。"
    parts = [f"{line.name}×{line.qty}" for line in result.cart]
    return "、".join(parts) + f"，共 {result.totals.count} 件 ¥{result.totals.total:.2f}"


def handle(request: ChatRequest) -> ChatResult:
    message = (request.message or "").strip()
    if not message:
        empty = cart_service.execute(CartRequest(cart=request.cart, actions=[]))
        return ChatResult(
            reply="你想吃点什么？",
            summary=_summary(empty),
            cart=empty.cart,
            totals=empty.totals,
        )

    snapshot = cart_service.execute(CartRequest(cart=request.cart, actions=[]))

    degraded = False
    raw_actions: list[dict] = []
    text = ""
    model_name = ""

    try:
        messages = [{"role": "system", "content": prompts.build_system_prompt(snapshot.cart)}]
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
        raw_actions, text = fallback.parse(message, snapshot.cart)

    actions, issues = _normalize(raw_actions)
    result = cart_service.execute(CartRequest(cart=request.cart, actions=actions))

    return ChatResult(
        reply=text or _default_reply(actions),
        summary=_summary(result),
        actions=actions,
        cart=result.cart,
        totals=result.totals,
        rejected=issues + result.rejected,
        warnings=result.warnings,
        checkout=result.checkout,
        degraded=degraded,
        model=model_name,
    )
