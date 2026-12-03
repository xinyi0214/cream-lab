"""购物车服务。金额只在这里算一次，前端和模型都不参与。

执行方式：客户端把自己手上的购物车和一批动作一起传上来，服务端按菜单重算一遍，
返回全量购物车。不做增量合并，避免双份真相。见 ARCHITECTURE.md 第 6 节。
"""

from app.schemas import (
    CartAction,
    CartIssue,
    CartLine,
    CartLineIn,
    CartRequest,
    CartResult,
    CartTotals,
    MenuItem,
)
from app.services import menu as menu_service
from app.services.guard import MAX_QTY, check_qty, sanitize_spec


def _canonical_key(item_id: str, spec: dict[str, list[str]]) -> str:
    """规格指纹。键排序、值排序，保证选项顺序不同也合并成同一行。"""
    parts = [f"{key}:{'+'.join(sorted(spec[key]))}" for key in sorted(spec)]
    return f"{item_id}|{'|'.join(parts)}"


def _unit_price(item: MenuItem, spec: dict[str, list[str]]) -> float:
    """基础价叠加规格与加料加价。全项目只有这一处算单价。"""
    price = item.price
    for group in item.specs:
        deltas = {option.label: option.delta for option in group.options}
        for label in spec.get(group.key, []):
            price += deltas.get(label, 0)
    return round(price, 2)


def _make_line(item: MenuItem, spec: dict[str, list[str]], qty: int) -> CartLine:
    unit_price = _unit_price(item, spec)
    return CartLine(
        key=_canonical_key(item.id, spec),
        item_id=item.id,
        name=item.name,
        unit=item.unit,
        qty=qty,
        unit_price=unit_price,
        line_total=round(unit_price * qty, 2),
        spec=spec,
    )


def _find(lines: list[CartLine], action: CartAction) -> int | None:
    """按规格指纹找行，没给指纹就按商品 id 找第一行。"""
    if action.key:
        for pos, line in enumerate(lines):
            if line.key == action.key:
                return pos
        return None
    if not action.item_id:
        return None
    for pos, line in enumerate(lines):
        if line.item_id == action.item_id:
            return pos
    return None


def _merge(lines: list[CartLine], fresh: CartLine) -> None:
    for line in lines:
        if line.key == fresh.key:
            line.qty = min(line.qty + fresh.qty, MAX_QTY)
            line.line_total = round(line.unit_price * line.qty, 2)
            return
    lines.append(fresh)


def compute_totals(lines: list[CartLine]) -> CartTotals:
    count = sum(line.qty for line in lines)
    total = round(sum(line.line_total for line in lines), 2)
    return CartTotals(count=count, total=total)


def _rebuild(rows: list[CartLineIn]) -> tuple[list[CartLine], list[CartIssue]]:
    """把客户端传来的购物车按菜单重算，价格与名称一概不信客户端。"""
    lines: list[CartLine] = []
    rejected: list[CartIssue] = []
    for row in rows:
        item = menu_service.get_item(row.item_id)
        if item is None:
            rejected.append(CartIssue(index=-1, type="cart", message=f"菜单里没有 {row.item_id}，已移除该行"))
            continue
        reason = check_qty(row.qty)
        if reason:
            rejected.append(CartIssue(index=-1, type="cart", message=f"{row.item_id}：{reason}，已移除该行"))
            continue
        spec, _ = sanitize_spec(item, row.spec)
        _merge(lines, _make_line(item, spec, row.qty))
    return lines, rejected


def _apply_add(lines, action, index, rejected, warnings) -> None:
    item = menu_service.get_item(action.item_id) if action.item_id else None
    if item is None:
        rejected.append(CartIssue(index=index, type=action.type, message=f"菜单里没有 {action.item_id}"))
        return
    qty = action.qty if action.qty is not None else 1
    reason = check_qty(qty)
    if reason:
        rejected.append(CartIssue(index=index, type=action.type, message=f"{item.name}：{reason}"))
        return
    spec, notes = sanitize_spec(item, action.spec)
    warnings.extend(CartIssue(index=index, type=action.type, message=note) for note in notes)
    _merge(lines, _make_line(item, spec, qty))


def _apply_set_qty(lines, action, index, rejected) -> None:
    pos = _find(lines, action)
    if pos is None:
        rejected.append(CartIssue(index=index, type=action.type, message="购物车里找不到这一项"))
        return
    qty = action.qty if action.qty is not None else 0
    if qty <= 0:
        lines.pop(pos)
        return
    if qty > MAX_QTY:
        rejected.append(CartIssue(index=index, type=action.type, message=f"单行数量不能超过 {MAX_QTY}"))
        return
    lines[pos].qty = qty
    lines[pos].line_total = round(lines[pos].unit_price * qty, 2)


def _apply_remove(lines, action, index, rejected) -> None:
    pos = _find(lines, action)
    if pos is None:
        rejected.append(CartIssue(index=index, type=action.type, message="购物车里找不到这一项"))
        return
    lines.pop(pos)


def execute(request: CartRequest) -> CartResult:
    lines, rejected = _rebuild(request.cart)
    warnings: list[CartIssue] = []
    checkout = False

    for index, action in enumerate(request.actions):
        if action.type == "add_item":
            _apply_add(lines, action, index, rejected, warnings)
        elif action.type == "set_qty":
            _apply_set_qty(lines, action, index, rejected)
        elif action.type == "remove_item":
            _apply_remove(lines, action, index, rejected)
        elif action.type == "clear_cart":
            lines.clear()
        else:
            checkout = True

    return CartResult(
        cart=lines,
        totals=compute_totals(lines),
        rejected=rejected,
        warnings=warnings,
        checkout=checkout,
    )
