"""AI 理解层的编排。一句话进，动作与回复出，动作的执行仍然交给 cart 服务。

这里补的是第三道闸之前的守门：白名单过滤与商品存在性校验。
动作过关之后还有一道原话对照，交给 grounding：顾客没点过的那一样不许加。
规格枚举与金额计算不在这里做，那是 guard 与 cart 的活，只做一次。
"""

import logging
from functools import lru_cache

from app.ai import addon as addon_align
from app.ai import fallback, grounding, llm, prompts, tools, wipe
from app.ai import focus as focus_align
from app.ai.grounding import closest as _closest
from app.schemas import (
    CartIssue,
    CartRequest,
    ChatRequest,
    ChatResult,
    Focus,
    PlanLineOut,
    PlanOut,
)
from app.services import cart as cart_service
from app.services import menu as menu_service
from app.services import planner

logger = logging.getLogger(__name__)

# 前端说带全部历史，这里只留一道防超窗的上限，正常对话碰不到
HISTORY_LIMIT = 50

FIELDS = {
    "add_item": ("item_id", "qty", "spec"),
    "add_combo": ("combo_id",),
    "set_qty": ("key", "item_id", "qty", "combo_id"),
    "set_spec": ("key", "item_id", "spec", "combo_id"),
    "remove_addon": ("key", "item_id", "addons", "combo_id"),
    "remove_item": ("key", "item_id", "combo_id"),
    "clear_cart": (),
    "checkout": (),
}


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

        if kind == "add_combo":
            combo_id = str(action.get("combo_id") or "")
            combo = menu_service.get_combo(combo_id)
            if combo is None:
                by_name = next((c for c in menu_service.get_menu().combos if c.name == combo_id), None)
                if by_name is None:
                    issues.append(CartIssue(index=index, type=kind, message=f"没有这个套餐 {combo_id}"))
                    continue
                combo = by_name
            action["combo_id"] = combo.id

        # 删单、改量、改规格、减料都可能带 combo_id。set_qty/remove_item 的 combo_id
        # 表示整套；set_spec/remove_addon 的 combo_id 只是行的定位条件，指明套餐里的那一行。
        # 模型偶尔给套餐名而不是 id，认得出就换回 id；认不出就留给服务端拒掉。
        if kind in ("set_qty", "remove_item", "set_spec", "remove_addon") and action.get("combo_id"):
            combo_id = str(action.get("combo_id") or "")
            combo = menu_service.get_combo(combo_id)
            if combo is None:
                by_name = next(
                    (c for c in menu_service.get_menu().combos if c.name == combo_id), None
                )
                if by_name is not None:
                    combo = by_name
            if combo is not None:
                action["combo_id"] = combo.id

        # set_qty/remove_item 只有只给 combo_id 才表示整套；同时带了 key 或 item_id 是定位
        # 套餐里那一行（模型常把 item_id 和 combo_id 一起给）。去掉 combo_id 走单行，
        # 避免「拿铁不要了」被当成删整套。
        if kind in ("set_qty", "remove_item") and action.get("combo_id") and (
            action.get("key") or action.get("item_id")
        ):
            action.pop("combo_id", None)

        # 改规格必须带内容。只说「改一下」而没给改什么，落到服务端只会变成一次空转，
        # 顾客却以为改好了，所以在这一层就拦下来问一句。
        if kind == "set_spec":
            spec = _clean_spec(action.get("spec"))
            if spec is None:
                issues.append(CartIssue(index=index, type=kind, message="没说要改成什么规格"))
                continue
            action["spec"] = spec

        # 减料必须说清减哪一样。模型偶尔照 set_spec 的习惯塞成 spec，能捞就捞，
        # 捞不到就问，别让它落成一次空转还以为减好了。
        if kind == "remove_addon":
            raw = action.get("addons")
            if raw is None and isinstance(row.get("spec"), dict):
                raw = next(iter(row["spec"].values()), None)
            if isinstance(raw, str):
                raw = [raw]
            addons = (
                list(dict.fromkeys(entry for entry in raw if isinstance(entry, str) and entry))
                if isinstance(raw, list)
                else []
            )
            if not addons:
                issues.append(CartIssue(index=index, type=kind, message="没说要减哪一样加料"))
                continue
            action["addons"] = addons

        actions.append(action)

    return actions, issues


def _default_reply(actions: list[dict]) -> str:
    """模型偶尔只给动作不给话，这里补一句，避免气泡是空的。"""
    kinds = {action["type"] for action in actions}
    if "checkout" in kinds:
        return "好，这就给你结账。"
    if "add_combo" in kinds:
        return "好，套餐给你点上了。"
    if "add_item" in kinds:
        return "好，给你加上了。"
    if "clear_cart" in kinds:
        return "清空了。"
    if kinds & {"set_qty", "remove_item", "set_spec", "remove_addon"}:
        return "改好了。"
    return "嗯，我在听。"


# 模型声称已经做完的动作词。它说「加了」却没给 tool_call，等于骗人，比说错更严重。
# 「再加」这种预测式说法也算，模型真机上就爱说「冰美式再加1杯」然后什么也不做。
CLAIM_DONE = (
    # 加购完成态
    "加了", "加好了", "再加", "再添", "给你加", "帮你加",
    # 删了再加回来的说法。M7 评测抓到：「冰美式又加回来了」不含「加了」，被整段兜底漏过
    "加回来", "又加", "补回来", "补上",
    # 删单完成态
    "去掉了", "删掉了", "撤了", "退掉了",
    # 改单完成态
    "改好了", "改成", "调成",
    # 其他
    "清空了", "结完账",
)

# 推荐和条件语境里的「给你加」不是完成态。「要哪个我再给你加」什么都没做，
# 按完成态改口会把整段推荐废掉，L2-07 第二轮就失去指代对象，一半概率红。
HEDGE = ("都行", "哪个", "哪样", "任选", "看你", "要不", "告诉我", "跟我说", "你说")


def _claims_done(text: str) -> bool:
    """是不是在声称已经办完了。

    以问号或「吗」结尾的一律不算，「要不要再加一份？」是正常的反问，不能改口。
    """
    stripped = text.rstrip()
    if not stripped or stripped.endswith(("？", "?", "吗", "呢")):
        return False
    if any(word in stripped for word in HEDGE):
        return False
    return any(word in stripped for word in CLAIM_DONE)


# 只用指代词说话时，模型在没有锚点的情况下会自己挑一个。挑错比多问一句贵得多。
ANAPHORA = ("那个", "这个", "它", "那些", "这些", "那杯", "这份", "那款", "那几样", "那份")

# 删和改都会丢东西，加购不会，所以只有这几种动作需要拦
DESTRUCTIVE = ("remove_item", "set_qty", "set_spec", "remove_addon")


def _ambiguous_targets(message: str, cart, focus: Focus | None):
    """这一句是不是在多候选、无锚点的情况下用指代词下了删改令。

    四个条件同时成立才认定有歧义，任何一个不成立就放行：
    购物车至少两行、话里没点具体商品名、用了指代词、没有可用的焦点。
    不带行指纹的老口径靠模型自觉；L2-05 后来出现模型自己编一个指纹塞进 remove_item，
    掐掉「没给指纹」这条，认了指纹就等于认了猜。
    """
    if len(cart) < 2:
        return None
    if any(item.name in message for item in menu_service.get_items()):
        return None
    if fallback._match_combo(message) is not None:
        return None
    if not any(word in message for word in ANAPHORA):
        return None
    # 焦点那一行还在，就不算歧义，直接按焦点办
    if focus and focus.key and any(line.key == focus.key for line in cart):
        return None
    return cart


def _row_supports_spec(item, keys: set[str]) -> bool:
    names = {group.key for group in item.specs} | {group.label for group in item.specs}
    return bool(keys) and keys <= names


def _combo_member(action: dict, cart_after):
    """set_spec/remove_addon 只给了 combo_id 时，按套餐里唯一支持的那一行定位。"""
    combo_id = action.get("combo_id")
    if not combo_id or cart_after is None:
        return None
    rows = [line for line in cart_after if line.combo_id == combo_id]
    if action.get("type") == "set_spec":
        keys = set((action.get("spec") or {}).keys())
        hits = []
        for line in rows:
            item = menu_service.get_item(line.item_id)
            if item is not None and _row_supports_spec(item, keys):
                hits.append(line)
        return hits[0] if len(hits) == 1 else None
    if action.get("type") == "remove_addon":
        labels = set(action.get("addons") or [])
        hits = []
        for line in rows:
            item = menu_service.get_item(line.item_id)
            if item is None:
                continue
            have: set[str] = set()
            for group in item.specs:
                if group.type == "multi":
                    have.update(line.spec.get(group.key) or [])
            if labels & have:
                hits.append(line)
        return hits[0] if len(hits) == 1 else None
    return None


def _supports_spec_line(line, spec: dict) -> bool:
    item = menu_service.get_item(line.item_id)
    if item is None or not spec:
        return False
    names = {group.key for group in item.specs} | {group.label for group in item.specs}
    return all(key in names for key in spec)


def _fill_spec_keys(actions: list[dict], lines, focus) -> list[dict]:
    """set_spec 模型偶尔只给 spec 不给行：焦点行支持就落焦点，全车只有一行支持才落它，不猜。

    L2-18 里模型输出过 {"type": "set_spec", "spec": {"addon": ["可可粉"]}}，没有 key 也没有
    item_id，落到服务端只能按找不到拒绝；顾客以为加上了。和 remove_addon 的定行同一口径。
    """
    out: list[dict] = []
    for action in actions:
        if (
            action.get("type") != "set_spec"
            or action.get("key")
            or action.get("item_id")
            or action.get("combo_id")
        ):
            out.append(action)
            continue
        spec = action.get("spec") or {}
        target = None
        if focus is not None:
            if focus.key:
                target = next((line for line in lines if line.key == focus.key), None)
            if target is None and focus.item_id:
                rows = [line for line in lines if line.item_id == focus.item_id]
                if len(rows) == 1:
                    target = rows[0]
            if target is not None and not _supports_spec_line(target, spec):
                target = None
        if target is None:
            rows = [line for line in lines if _supports_spec_line(line, spec)]
            if len(rows) == 1:
                target = rows[0]
        if target is None:
            out.append(action)
            continue
        out.append({**action, "key": target.key})
    return out


def _action_item(action: dict, cart_after=None):
    """动作指的是哪个商品。删单后行已经不在了，从指纹前缀把 id 捞回来。"""
    item_id = action.get("item_id")
    if not item_id and action.get("key"):
        item_id = str(action["key"]).split("|")[0]
    if item_id:
        return menu_service.get_item(item_id)
    line = _combo_member(action, cart_after)
    return menu_service.get_item(line.item_id) if line is not None else None


def _describe(actions: list[dict], cart_after) -> str:
    """按动作生成一句带商品名的话。"""
    parts: list[str] = []
    for action in actions:
        kind = action.get("type")
        item = _action_item(action, cart_after)
        name = item.name if item else ""
        unit = item.unit if item else "份"
        combo = menu_service.get_combo(str(action.get("combo_id") or ""))
        if kind == "add_item" and item:
            parts.append(f"{name}加了{action.get('qty') or 1}{unit}")
        elif kind == "add_combo" and combo is not None:
            names = "和".join(_combo_names(combo))
            parts.append(f"{combo.name}给你点上了，里面有{names}")
        elif kind == "set_qty" and combo is not None:
            qty = action.get("qty") or 0
            if qty > 0:
                parts.append(f"{combo.name}改成{qty}份")
            else:
                parts.append(f"{combo.name}去掉了")
        elif kind == "remove_item" and combo is not None:
            parts.append(f"{combo.name}去掉了")
        elif kind == "set_qty":
            line = next((row for row in cart_after if row.key == action.get("key")), None)
            if line is not None:
                parts.append(f"{line.name}改成{line.qty}{line.unit}")
            elif item is not None:
                parts.append(f"{name}改好了")
        elif kind == "remove_item" and item:
            parts.append(f"{name}去掉了")
        elif kind == "remove_addon" and item:
            labels = "、".join(action.get("addons") or [])
            parts.append(f"{name}去掉了{labels}" if labels else f"{name}改好了")
        elif kind == "set_spec" and item:
            picked = (action.get("spec") or {})
            labels = "、".join(dict.fromkeys(v for values in picked.values() for v in values))
            if not labels:
                parts.append(f"{name}改好了")
            elif "addon" in picked:
                parts.append(f"{name}加了{labels}")
            else:
                parts.append(f"{name}改成{labels}")
        elif kind == "clear_cart":
            parts.append("购物车清空了")
    return "，".join(parts) + "。" if parts else ""


def _combo_names(combo) -> list[str]:
    names: list[str] = []
    for pick in combo.items:
        item = menu_service.get_item(pick.item_id)
        if item is not None:
            names.append(f"{item.name}×{pick.qty}" if pick.qty > 1 else item.name)
    return names


def _spoken_names(actions: list[dict], cart_after=None) -> set[str]:
    """这些动作该在话里点出哪些名字。套餐点的是套餐名，不是里面每一样。"""
    names: set[str] = set()
    for action in actions:
        if action.get("type") in ("add_combo", "set_qty", "remove_item") and action.get("combo_id"):
            combo = menu_service.get_combo(str(action.get("combo_id") or ""))
            if combo is not None:
                names.add(combo.name)
            continue
        item = _action_item(action, cart_after)
        if item is not None:
            names.add(item.name)
    return names


def _speak_with_names(reply: str, actions: list[dict], cart_after) -> str:
    """话术里必须点出动了哪个商品。模型不肯说，服务端替它说。

    这句话不只是礼貌问题，它是下一轮指代的锚点。真机跑下来模型在 function calling
    模式下稳定输出「好，给你加上了」，提示词加了硬性要求也照旧，所以这里不靠概率。
    """
    if not actions:
        return reply
    names = _spoken_names(actions, cart_after)
    if not names or any(name in reply for name in names):
        return reply
    return _describe(actions, cart_after) or reply


def _summary(result) -> str:
    """动作摘要，服务端生成，金额只从这里出。"""
    if not result.cart:
        return "购物车是空的。"
    parts = [f"{line.name}×{line.qty}" for line in result.cart]
    tail = f"，共 {result.totals.count} 件 ¥{result.totals.total:.2f}"
    if result.totals.discount > 0:
        tail += f"，套餐省了 {result.totals.discount:g} 元（原价 ¥{result.totals.subtotal:.2f}）"
    return "、".join(parts) + tail


# ---------- L3 配餐 ----------


@lru_cache(maxsize=1)
def _main_ids() -> frozenset[str]:
    return frozenset(item.id for item in menu_service.get_items() if item.cat in planner.MAIN_CATS)


@lru_cache(maxsize=1)
def _drink_ids() -> frozenset[str]:
    return frozenset(item.id for item in menu_service.get_items() if item.cat in planner.DRINK_CATS)


def _extract_plan(raw: list[dict]) -> tuple[dict | None, list[dict]]:
    """把 plan_meal 从动作里摘出来。它不产生购物车动作，由配餐器接管。"""
    plan_call: dict | None = None
    rest: list[dict] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        kind = row.get("type") or row.get("name")
        if kind == tools.PLAN_TOOL and plan_call is None:
            plan_call = row
        else:
            rest.append(row)
    return plan_call, rest


def _plan_request(call: dict) -> planner.PlanRequest:
    people = call.get("people")
    try:
        people = int(people) if people is not None else 1
    except (TypeError, ValueError):
        people = 1

    budget = call.get("budget")
    try:
        budget = float(budget) if budget is not None else None
    except (TypeError, ValueError):
        budget = None

    avoid = call.get("avoid_tags")
    if not isinstance(avoid, list):
        avoid = []

    return planner.PlanRequest(
        people=people,
        budget=budget,
        sweetness=str(call.get("sweetness") or "any"),
        avoid_tags=tuple(str(tag) for tag in avoid if tag),
    )


def _pick_actions(picks) -> list[dict] | None:
    """把模型给的 picks 变成动作。任何一个商品对不上就整份作废，不做局部修补。"""
    if not isinstance(picks, list) or not picks:
        return None

    actions: list[dict] = []
    for row in picks:
        if not isinstance(row, dict):
            return None
        item = _resolve_item(str(row.get("item_id") or ""))
        if item is None:
            return None
        qty = row.get("qty")
        qty = qty if isinstance(qty, int) and 1 <= qty <= 6 else 1
        action: dict = {"type": "add_item", "item_id": item.id, "qty": qty}
        spec = _clean_spec(row.get("spec"))
        if spec:
            action["spec"] = spec
        actions.append(action)
    return actions or None


def _picks_ok(actions: list[dict], req: planner.PlanRequest, probe) -> bool:
    """模型自己排的那一桌，够不够格直接采用。

    四条同时成立才放行：没有商品被拒、不超预算、人人有得吃、忌口和甜度没破。
    任何一条不成立都交回配餐器，不在这里打补丁。
    """
    if not actions or probe.rejected:
        return False
    if req.budget is not None and probe.totals.total > req.budget:
        return False

    mains = sum(line.qty for line in probe.cart if line.item_id in _main_ids())
    if mains < req.people:
        return False

    for line in probe.cart:
        item = menu_service.get_item(line.item_id)
        if item is None:
            return False
        if any(tag in item.tags for tag in req.avoid_tags):
            return False
        if req.sweetness == "low" and item.sweet_level >= 3:
            return False
    return True


def _plan_reason(req: planner.PlanRequest, probe) -> str:
    mains = sum(line.qty for line in probe.cart if line.item_id in _main_ids())
    drinks = sum(line.qty for line in probe.cart if line.item_id in _drink_ids())
    parts = [f"按 {req.people} 人配了 {mains} 份主体"]
    if drinks:
        parts.append(f"{drinks} 杯饮品")
    tail = f"，一共 {probe.totals.total:g} 元"
    if req.budget is not None:
        tail += f"，预算还剩 {req.budget - probe.totals.total:g} 元"
    return "，".join(parts) + tail + "。"


def _plan_out(
    req: planner.PlanRequest,
    cart_after,
    totals,
    reason: str,
    source: str,
    relaxed: bool = False,
) -> PlanOut:
    lines = []
    for line in cart_after:
        item = menu_service.get_item(line.item_id)
        lines.append(
            PlanLineOut(
                item_id=line.item_id,
                name=line.name,
                qty=line.qty,
                unit=line.unit,
                cat=item.cat if item else "",
                line_total=line.line_total,
            )
        )
    return PlanOut(
        people=req.people,
        budget=req.budget,
        total=totals.total,
        count=totals.count,
        remaining=round(req.budget - totals.total, 2) if req.budget is not None else None,
        reason=reason,
        relaxed=relaxed,
        source=source,
        lines=lines,
    )


def _resolve_plan(
    call: dict,
    request: ChatRequest,
    snapshot,
    message: str,
) -> tuple[str, list[dict], str, bool]:
    """配餐主流程。

    返回 模式 / 要执行的动作 / 服务端说明 / 是否放宽了甜度。
    模式为 ask 或 infeasible 时不动购物车，说明就是这一轮要说的话。
    """
    req = _plan_request(call)
    # replace_existing 是模型填的，不能全信。车里有东西时它还要求整桌重来，
    # 必须顾客自己也说过清空或者重新配，否则照问，见 docs/10 第 27 节。
    replace = bool(call.get("replace_existing")) and wipe.authorized(message)

    # 车里有东西又没确认替换，先问。这是顾客自己定的规矩：
    # 一句话配一桌容易把他刚加的东西冲掉，必须先问一句。
    if snapshot.cart and not replace:
        return "ask", [], wipe.ask(snapshot.cart), False

    picks = _pick_actions(call.get("picks"))
    if picks:
        probe = cart_service.execute(CartRequest(cart=[], actions=picks))
        if _picks_ok(picks, req, probe):
            actions = ([{"type": "clear_cart"}] if snapshot.cart else []) + picks
            return "model", actions, _plan_reason(req, probe), False

    result = planner.plan(req, menu_service.get_menu())
    if not result.feasible:
        return "infeasible", [], result.reason, False

    actions = ([{"type": "clear_cart"}] if snapshot.cart else []) + [
        {"type": "add_item", "item_id": line.item_id, "qty": line.qty, "spec": line.spec}
        for line in result.lines
    ]
    return "planner", actions, result.reason, result.relaxed_sweetness


def _plan_reply(text: str, plan: PlanOut) -> str:
    """配餐这一轮说的话。

    模型话里已经点出商品名就照用；没点出来就把服务端算好的说明接在后面，
    免得顾客只听到一句「配好了」却不知道配了什么。
    """
    names = {line.name for line in plan.lines}
    if text and any(name in text for name in names):
        return text
    if text:
        return f"{text} {plan.reason}"
    return plan.reason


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
        elif kind == "add_combo":
            # 焦点记成整个套餐，同时留着第一行的指纹供删单、改量用。
            # 顾客接着说「再来一份」时再加一整套，见 docs/10 第 33 节。
            combo_id = action.get("combo_id")
            rows = [line for line in cart_after if combo_id and line.combo_id == combo_id]
            if rows:
                line = rows[0]
                return Focus(item_id=line.item_id, key=line.key, qty=line.qty, combo_id=combo_id)
        elif kind in ("set_qty", "remove_item"):
            combo_id = action.get("combo_id")
            if combo_id:
                rows = [line for line in cart_after if line.combo_id == combo_id]
                if rows:
                    line = rows[0]
                    return Focus(item_id=line.item_id, key=line.key, qty=line.qty, combo_id=combo_id)
                # 整套删掉了也记住是这个套餐，下一句「再来一份」还能认得
                combo = menu_service.get_combo(combo_id)
                first = combo.items[0].item_id if combo is not None and combo.items else None
                return Focus(item_id=first, combo_id=combo_id)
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
        elif kind in ("set_spec", "remove_addon"):
            # 改规格、减料只动套餐里的那一行，焦点记那一行，不记整套：
            # 下一句「那个不要了」删的是这一行，不是整个套餐。
            key = action.get("key")
            combo_id = action.get("combo_id")
            item_id = action.get("item_id")
            if not item_id and key:
                item_id = str(key).split("|")[0]
            if not combo_id and key:
                parts = str(key).split("|")
                combo_id = parts[1] if len(parts) > 1 and parts[1] != "-" else None
            rows = [
                line for line in cart_after
                if (not item_id or line.item_id == item_id)
                and (not combo_id or line.combo_id == combo_id)
            ]
            if rows:
                line = rows[0]
                return Focus(item_id=line.item_id, key=line.key, qty=line.qty)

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

    plan_call, rest_actions = _extract_plan(raw_actions)
    if plan_call is not None:
        # 配餐和逐个加购是两条路，同时出现说明模型没听劝，只走配餐这条
        if rest_actions:
            logger.warning("配餐同时给了购物车动作，已忽略：%s", rest_actions)

        mode, plan_actions, plan_reason, relaxed = _resolve_plan(
            plan_call, request, snapshot, message
        )

        if mode in ("ask", "infeasible"):
            idle = cart_service.execute(CartRequest(cart=request.cart, actions=[]))
            return ChatResult(
                reply=plan_reason,
                summary=_summary(idle),
                cart=idle.cart,
                totals=idle.totals,
                degraded=degraded,
                model=model_name,
                focus=request.focus,
            )

        result = cart_service.execute(CartRequest(cart=request.cart, actions=plan_actions))
        plan = _plan_out(
            _plan_request(plan_call),
            result.cart,
            result.totals,
            plan_reason,
            mode,
            relaxed,
        )
        reply = _plan_reply(text, plan)
        logger.info(
            "plan ok source=%s total=%.2f count=%d relaxed=%s",
            mode,
            result.totals.total,
            result.totals.count,
            relaxed,
        )
        return ChatResult(
            reply=reply,
            summary=_summary(result),
            actions=plan_actions,
            cart=result.cart,
            totals=result.totals,
            rejected=result.rejected,
            warnings=result.warnings,
            checkout=result.checkout,
            degraded=degraded,
            model=model_name,
            focus=_next_focus(request.focus, plan_actions, result.cart, reply),
            plan=plan,
        )

    actions, issues = _normalize(raw_actions)
    actions = _fill_spec_keys(actions, snapshot.cart, request.focus)

    # 整车清空必须有原话依据。模型绕过配餐器自己 add_item 再补 clear_cart 时，
    # 配餐器那条「车里有东西先问」根本走不到，顾客刚加的那份就被冲掉了。
    actions, wipe_ask, wipe_issue, wipe_note = wipe.guard(actions, message, snapshot.cart)
    blocked = wipe_issue is not None
    if wipe_issue is not None:
        logger.warning("整车清空未获授权：%s | %s", wipe_note, message)
        issues.append(wipe_issue)
        text = wipe_ask

    # 模型会说一套做一套：顾客点的是菜单上没有的东西，它嘴上说没有、动作里却
    # 加了一样沾边的。这是会真花钱的错误，按原话再核一遍，核不过就不执行。
    actions, ground_issues, ground_ask = grounding.check(actions, message, text)
    blocked = blocked or bool(ground_issues)
    issues.extend(ground_issues)
    if ground_ask and (not text or _claims_done(text) or not text.rstrip().endswith(("？", "?"))):
        # 模型那句没说成一件没发生的事才留用，否则换成服务端问的一句
        text = ground_ask

    # 减加料得先定行。模型和规则引擎都可能只说「减可可粉」不给行，
    # 定不下来时这一轮只问不改，见 docs/10 第 26 节。
    # 先翻动词：模型拿并集动作说「去掉」，车不会变但话已经说了，见第 28 节。
    actions, reword_reply, reword_note = addon_align.reword(
        actions, message, snapshot.cart, request.focus
    )
    if reword_note:
        logger.warning("去掉说法改成了减法：%s", reword_note)
        text = reword_reply

    actions, addon_ask, addon_note = addon_align.resolve(actions, snapshot.cart, request.focus)
    if addon_note:
        logger.warning("减料定行：%s", addon_note)
    if addon_ask:
        blocked = True
        if not text or _claims_done(text) or not text.rstrip().endswith(("？", "?")):
            text = addon_ask

    # 纯指代句里顾客没说点哪一样，说的就是焦点那一行。模型挑错了不要紧，服务端替他定，
    # 连话术一起换，否则会变成嘴上说提拉米苏、车里加冰美式，见 docs/10 第 25 节。
    actions, focus_reply, moved = focus_align.align(actions, message, snapshot.cart, request.focus)
    if moved:
        logger.warning("指代对齐：%s", moved)
        text = focus_reply or text

    # 多行购物车、没有可用焦点、话里只用指代词，这时模型给的删改基本都是猜的。
    # 提示词在 M5 能压住，M6 加了配餐规则后压不住了，所以这条改由代码守。
    if actions:
        targets = _ambiguous_targets(message, snapshot.cart, request.focus)
        if targets and any(action["type"] in DESTRUCTIVE for action in actions):
            names = "、".join(line.name for line in targets[:3])
            idle = cart_service.execute(CartRequest(cart=request.cart, actions=[]))
            logger.info("指代不明已拦截：%s", message)
            return ChatResult(
                reply=f"你是指{names}里的哪一个？",
                summary=_summary(idle),
                cart=idle.cart,
                totals=idle.totals,
                degraded=degraded,
                model=model_name,
                focus=request.focus,
            )

    # 模型没给 tool_call 时，一律先用规则引擎试一次。分两种情形：
    # 一种是它嘴上说做了、实际什么也没做，这种话不能原样送到顾客眼前；
    # 另一种是它干脆没听懂、回了一句反问，其实规则引擎认得，就该把事办了。
    # 规则引擎只在明确命中时才吐动作，知识问答和真正的反问它给不出动作，不会误吞。
    # 刚被二次校验拦下的不再补：补出来多半是同一笔替换，换条路再犯一次。
    if not actions and not degraded and not blocked:
        retry_actions, retry_reply = fallback.parse(message, snapshot.cart, request.focus)
        retry_clean, retry_issues = _normalize(retry_actions)
        retry_clean = _fill_spec_keys(retry_clean, snapshot.cart, request.focus)
        retry_clean, retry_ground, retry_ask = grounding.check(retry_clean, message, retry_reply)
        retry_clean, retry_addon_ask, retry_note = addon_align.resolve(
            retry_clean, snapshot.cart, request.focus
        )
        if retry_note:
            logger.warning("减料定行：%s", retry_note)
        retry_ask = retry_ask or retry_addon_ask
        retry_issues = retry_issues + retry_ground
        if retry_clean:
            logger.warning("模型没给 tool_call，规则引擎补上：%s", retry_clean)
            actions, issues = retry_clean, retry_issues
            # 模型原来那句在撒谎或者只是反问，换成规则引擎按动作生成的说法
            if _claims_done(text) or not text:
                text = retry_reply
        elif retry_ask:
            # 兜底也想把不存在的东西换成别的，这一轮只问不改，见 docs/10 第 23 节
            issues.extend(retry_issues)
            text = retry_ask
        elif retry_reply.rstrip().endswith(("？", "?")) and _claims_done(text):
            # 规则引擎也办不成，但它说清了自己在问什么。模型那句在说已经改了，
            # 原样送出去就是骗人，换成规则引擎的反问，见 docs/10 第 28 节
            logger.warning("模型声称已处理但规则引擎只能反问，改口：%s", text)
            text = retry_reply
        elif retry_issues:
            # 兜底想加购，但这家店不该加：原话里点的是别的东西，或者顾客其实在问。
            # 车不能动，记录要留下，否则实跑看起来像「模型本来就没加」，没法取证。
            # 问句那条不改口：模型答得对，改成「没把握」会把推荐也一起废掉，见 L2-07。
            issues.extend(retry_issues)
            if _claims_done(text) and any(issue.type != "ask" for issue in retry_ground):
                logger.warning("模型声称已处理但兜底被拦，改口")
                text = "这句我有点没把握，你是想加一份，还是想改点什么？"
        elif _claims_done(text):
            # 把原文打出来：这条改口会在推荐类回复上误伤，没有原文查不出命中了哪个词
            logger.warning("模型声称已处理但无动作，规则引擎也补不出来，改口：%s", text)
            text = "这句我有点没把握，你是想加一份，还是想改点什么？"

    result = cart_service.execute(CartRequest(cart=request.cart, actions=actions))
    # 空车结账被 cart 拒了，模型那句「好，这就给你结账」不能原样送出去，
    # 否则嘴上答应了、实际没结算，顾客会以为已经下单。
    if any(issue.type == "checkout" for issue in result.rejected):
        logger.warning("空车结账已拦：%s", message)
        text = "购物车还是空的，先挑点东西吧，想吃什么可以直接说。"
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
