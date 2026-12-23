"""购物车服务。金额只在这里算一次，前端和模型都不参与。

执行方式：客户端把自己手上的购物车和一批动作一起传上来，服务端按菜单重算一遍，
返回全量购物车。不做增量合并，避免双份真相。见 ARCHITECTURE.md 第 6 节。

套餐不进购物车，展开成真实商品行，每行带 combo_id。折扣在算合计时按组现算，
所以顾客删掉套餐里的一样东西，优惠会自动收回，不需要额外写一套撤销逻辑。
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
from app.services import pricing
from app.services.guard import MAX_QTY, check_qty, sanitize_spec


def _canonical_key(item_id: str, spec: dict[str, list[str]], combo_id: str | None) -> str:
    """规格指纹。键排序、值排序，保证选项顺序不同也合并成同一行。

    combo_id 也算进指纹：套餐里的一份提拉米苏和顾客单点的一份是两件事，
    价格算法不同，不能合成一行，否则折扣会串到单点的那份上。
    """
    parts = [f"{key}:{'+'.join(sorted(spec[key]))}" for key in sorted(spec)]
    return f"{item_id}|{combo_id or '-'}|{'|'.join(parts)}"


def _make_line(item: MenuItem, spec: dict[str, list[str]], qty: int,
               combo_id: str | None = None) -> CartLine:
    unit_price = pricing.unit_price(item, spec)
    return CartLine(
        key=_canonical_key(item.id, spec, combo_id),
        item_id=item.id,
        name=item.name,
        unit=item.unit,
        qty=qty,
        unit_price=unit_price,
        line_total=round(unit_price * qty, 2),
        spec=spec,
        combo_id=combo_id,
    )


def _find(lines: list[CartLine], action: CartAction) -> int | None:
    """按规格指纹找行，没给指纹就按商品 id 找第一行。

    带 combo_id 时只在这个套餐展开的行里找：同一个商品单点一份、套餐里又有一份，
    靠 combo_id 指明要动的是套餐里的那一行，不会落到先出现的那一行上。
    """
    pool = [
        (pos, line) for pos, line in enumerate(lines)
        if not action.combo_id or line.combo_id == action.combo_id
    ]
    if action.key:
        for pos, line in pool:
            if line.key == action.key:
                return pos
        return None
    if not action.item_id:
        return None
    for pos, line in pool:
        if line.item_id == action.item_id:
            return pos
    return None


def _multi_labels(line: CartLine) -> list[str]:
    """这一行身上带的多选选项，减加料和套餐里唯一命中都按它认。"""
    item = menu_service.get_item(line.item_id)
    if item is None:
        return []
    labels: list[str] = []
    for group in item.specs:
        if group.type == "multi":
            labels.extend(line.spec.get(group.key) or [])
    return labels


def _supports_spec(line: CartLine, spec: dict[str, list[str]]) -> bool:
    """这一行的商品认不认这组规格键。套餐里只点了套餐名时用它找唯一能改的那一行。"""
    item = menu_service.get_item(line.item_id)
    if item is None or not spec:
        return False
    names = {group.key for group in item.specs} | {group.label for group in item.specs}
    return all(key in names for key in spec)


def _merge(lines: list[CartLine], fresh: CartLine) -> None:
    for line in lines:
        if line.key == fresh.key:
            line.qty = min(line.qty + fresh.qty, MAX_QTY)
            line.line_total = round(line.unit_price * line.qty, 2)
            return
    lines.append(fresh)


def compute_totals(lines: list[CartLine], discount: float | None = None) -> CartTotals:
    """合计。discount 传进来就不重算，execute 已经算过一遍，免得同一个数算两次。"""
    count = sum(line.qty for line in lines)
    subtotal = round(sum(line.line_total for line in lines), 2)
    if discount is None:
        discount = pricing.combo_discount(lines, menu_service.get_menu())[0]
    return CartTotals(
        count=count,
        subtotal=subtotal,
        discount=discount,
        total=round(subtotal - discount, 2),
    )


def _rebuild(rows: list[CartLineIn]) -> tuple[list[CartLine], list[CartIssue]]:
    """把客户端传来的购物车按菜单重算，价格与名称一概不信客户端。"""
    lines: list[CartLine] = []
    rejected: list[CartIssue] = []
    for row in rows:
        item = menu_service.get_item(row.item_id)
        if item is None:
            rejected.append(CartIssue(index=-1, type="cart", message=f"菜单里没有 {row.item_id}，已移除该行"))
            continue
        if not item.active:
            rejected.append(CartIssue(index=-1, type="cart", message=f"{item.name}已经下架，已移除该行"))
            continue
        reason = check_qty(row.qty)
        if reason:
            rejected.append(CartIssue(index=-1, type="cart", message=f"{row.item_id}：{reason}，已移除该行"))
            continue
        # 套餐下架或改名时，商品本身还有效，只把标记摘掉，不整行拒掉
        combo = menu_service.get_combo(row.combo_id) if row.combo_id else None
        combo_id = combo.id if combo is not None and combo.active else None
        spec, _ = sanitize_spec(item, row.spec)
        _merge(lines, _make_line(item, spec, row.qty, combo_id))
    return lines, rejected


def _apply_add(lines, action, index, rejected, warnings) -> None:
    item = menu_service.get_item(action.item_id) if action.item_id else None
    if item is None:
        rejected.append(CartIssue(index=index, type=action.type, message=f"菜单里没有 {action.item_id}"))
        return
    if not item.active:
        rejected.append(CartIssue(index=index, type=action.type, message=f"{item.name}已经下架"))
        return
    qty = action.qty if action.qty is not None else 1
    reason = check_qty(qty)
    if reason:
        rejected.append(CartIssue(index=index, type=action.type, message=f"{item.name}：{reason}"))
        return
    spec, notes = sanitize_spec(item, action.spec)
    warnings.extend(CartIssue(index=index, type=action.type, message=note) for note in notes)
    _merge(lines, _make_line(item, spec, qty))


def _apply_combo(lines, action, index, rejected, warnings) -> None:
    """套餐展开。展成哪些商品、各几份，只有服务端说了算，前端和模型都不许自己拼。"""
    combo = menu_service.get_combo(action.combo_id) if action.combo_id else None
    if combo is None:
        rejected.append(CartIssue(index=index, type=action.type, message=f"没有这个套餐 {action.combo_id}"))
        return
    if not combo.active:
        rejected.append(CartIssue(index=index, type=action.type, message=f"{combo.name}已经下架"))
        return
    items = []
    for pick in combo.items:
        item = menu_service.get_item(pick.item_id)
        if item is None or not item.active:
            rejected.append(CartIssue(index=index, type=action.type,
                                      message=f"套餐 {combo.name} 里的 {pick.item_id} 已下架，这个套餐暂时点不了"))
            return
        items.append((item, pick))
    rows = [line for line in lines if line.combo_id == combo.id]
    if rows:
        sets, whole = _combo_sets_in(combo, rows)
        if not whole:
            # 套餐被删散、或某样份数被单独改过：说「再来一份」不是再叠一套了事，
            # 旧散行也一起并入整套比例，缺项补回、多出的削掉，折扣随之恢复。
            _set_combo_sets(lines, combo, max(sets, 1) + 1, action.type, index, rejected, warnings, "加到")
            return
    for item, pick in items:
        spec, notes = sanitize_spec(item, menu_service.default_spec(item))
        warnings.extend(CartIssue(index=index, type=action.type, message=note) for note in notes)
        _merge(lines, _make_line(item, spec, pick.qty, combo.id))


def _apply_remove_addon(lines, action, index, rejected, warnings) -> None:
    """把一行里的某个加料减掉，数量不动。

    减料和加料不是一个方向的合并，不能塞进 set_spec 的并集里：那样「不要可可粉」
    会被并成「还要可可粉」。单独一个动作，减完按新规格重造行，价格随之降回去。

    说到减、实际没得减的，一律说清楚，不当成成功：
    「本来就没加」和「减掉了」在顾客那边是两件事，不能混。
    """
    pos = _find(lines, action)
    if pos is None and action.combo_id and not action.key and not action.item_id:
        # 只点了套餐、没点哪一样：套餐里恰好一行带这个料才落它，多行都有就问一句
        rows = [(pos, line) for pos, line in enumerate(lines) if line.combo_id == action.combo_id]
        combo = menu_service.get_combo(str(action.combo_id))
        label = combo.name if combo is not None else "这个套餐"
        drop = [item for item in (action.addons or []) if item]
        if not rows:
            rejected.append(CartIssue(index=index, type=action.type, message="购物车里没有这个套餐里的这一项"))
            return
        holders = [(pos, line) for pos, line in rows if set(drop) & set(_multi_labels(line))]
        if len(holders) > 1:
            names = "、".join(dict.fromkeys(line.name for _, line in holders))
            rejected.append(CartIssue(
                index=index, type=action.type,
                message=f"{label}里带了{'、'.join(drop)}的有 {names}，要去掉哪一份？",
            ))
            return
        if not holders:
            rejected.append(CartIssue(
                index=index, type=action.type,
                message=f"{label}里没有加了{'、'.join(drop)}的行",
            ))
            return
        pos = holders[0][0]
    if pos is None:
        rejected.append(CartIssue(index=index, type=action.type, message="购物车里找不到这一项"))
        return

    line = lines[pos]
    item = menu_service.get_item(line.item_id)
    if item is None:
        rejected.append(CartIssue(index=index, type=action.type,
                                  message=f"菜单里没有 {line.item_id}，这行先清掉"))
        lines.pop(pos)
        return

    groups = [spec for spec in item.specs if spec.type == "multi"]
    if not groups:
        rejected.append(CartIssue(index=index, type=action.type,
                                  message=f"{item.name}没有可以去掉的选项"))
        return

    drop = list(dict.fromkeys(label for label in (action.addons or []) if label))
    if not drop:
        rejected.append(CartIssue(index=index, type=action.type, message="没说要减哪一样"))
        return

    # 多选组可能不止一组：甜品只有加料，蛋糕只有装饰。按标签认组，
    # 不取第一组，将来一款商品同时有加料和装饰时才不会减错组。
    group = next(
        (spec for spec in groups if any(label in {o.label for o in spec.options} for label in drop)),
        None,
    )
    if group is None:
        allowed = "、".join(option.label for spec in groups for option in spec.options)
        rejected.append(CartIssue(index=index, type=action.type,
                                  message=f"{item.name}能去掉的是 {allowed}，没有 {'、'.join(drop)}"))
        return

    allowed = [option.label for option in group.options]
    unknown = [label for label in drop if label not in allowed]
    if unknown:
        rejected.append(CartIssue(index=index, type=action.type,
                                  message=f"{item.name}的{group.label}里没有 {'、'.join(unknown)}"))
        return

    current = list(line.spec.get(group.key) or [])
    missing = [label for label in drop if label not in current]
    remain = [label for label in current if label not in drop]
    if missing:
        # 只报没减成的那几样，真减掉的照样减。一句话说完，别让顾客以为全失败了
        rejected.append(CartIssue(index=index, type=action.type,
                                  message=f"{item.name}这份本来就没有 {'、'.join(missing)}"))
        if remain == current:
            return

    merged = {key: list(values) for key, values in line.spec.items()}
    merged[group.key] = remain
    spec, notes = sanitize_spec(item, merged)
    warnings.extend(CartIssue(index=index, type=action.type, message=note) for note in notes)

    fresh = _make_line(item, spec, line.qty, line.combo_id)
    lines.pop(pos)
    _merge(lines, fresh)


def _combo_pick_qty(combo_id: str) -> dict[str, int]:
    """套餐里每样商品一套含几份。套餐定义变了，用它现算，不沿用行里的旧比例。"""
    combo = menu_service.get_combo(combo_id)
    if combo is None:
        return {}
    picks: dict[str, int] = {}
    for pick in combo.items:
        picks[pick.item_id] = picks.get(pick.item_id, 0) + pick.qty
    return picks


def _resize_combo_item(rows: list[CartLine], target: int) -> None:
    """把同一商品在套餐里的几行凑够或压到 target 份。不够补第一行，多了从后往前压。"""
    total = sum(line.qty for line in rows)
    if total < target:
        line = rows[0]
        line.qty += target - total
        line.line_total = round(line.unit_price * line.qty, 2)
        return
    cut = total - target
    for line in reversed(rows):
        if cut <= 0:
            break
        take = min(line.qty, cut)
        line.qty -= take
        cut -= take
        line.line_total = round(line.unit_price * line.qty, 2)


def _combo_sets_in(combo, rows: list[CartLine]) -> tuple[int, bool]:
    """现有套餐行凑出几套、是不是正好整套。

    缺项、某样份数不足或超出、夹了套餐定义外的行，都不算整好(whole=False)；
    这样 add_combo 才会把旧散行并进同一套比例，而不是再叠一整套。
    """
    picks = _combo_pick_qty(combo.id)
    if not picks:
        return 0, False
    totals: dict[str, int] = {}
    for line in rows:
        totals[line.item_id] = totals.get(line.item_id, 0) + line.qty
    if any(item_id not in picks for item_id in totals):
        return 0, False
    sets = min(totals.get(item_id, 0) // per_set for item_id, per_set in picks.items())
    whole = sets > 0 and all(
        totals.get(item_id, 0) == per_set * sets for item_id, per_set in picks.items()
    )
    return sets, whole


def _set_combo_sets(lines, combo, sets: int, action_type: str, index: int,
                    rejected, warnings, verb: str) -> bool:
    """把该套餐的行按定义归位成 sets 套。

    缺失商品按默认规格补回，已有商品按 item_id 汇总后只调总份数、保留规格；
    先全量校验再落地，任何一项不满足整条拒绝，购物车保持原样。
    """
    picks = _combo_pick_qty(combo.id)
    todo: list[tuple[MenuItem, int]] = []
    for item_id, per_set in picks.items():
        item = menu_service.get_item(item_id)
        if item is None or not item.active:
            rejected.append(CartIssue(
                index=index, type=action_type,
                message=f"套餐 {combo.name} 里的 {item_id} 已下架，这个套餐暂时改不了",
            ))
            return False
        target = per_set * sets
        reason = check_qty(target)
        if reason:
            rejected.append(CartIssue(
                index=index, type=action_type,
                message=f"套餐 {combo.name} {verb} {sets} 套后，{item.name}：{reason}",
            ))
            return False
        todo.append((item, target))

    by_item: dict[str, list[CartLine]] = {}
    for line in lines:
        if line.combo_id == combo.id:
            by_item.setdefault(line.item_id, []).append(line)

    added: list[CartLine] = []
    for item, target in todo:
        existing = by_item.get(item.id)
        if existing:
            _resize_combo_item(existing, target)
            continue
        spec, notes = sanitize_spec(item, menu_service.default_spec(item))
        warnings.extend(CartIssue(index=index, type=action_type, message=note) for note in notes)
        fresh = _make_line(item, spec, target, combo.id)
        added.append(fresh)
        by_item[item.id] = [fresh]

    lines[:] = [line for line in lines if not (line.combo_id == combo.id and line.qty <= 0)]
    if added:
        # 补回来的行接在该套餐原有展开行后面，按套餐定义顺序，和第一次展开时一致
        positions = [pos for pos, line in enumerate(lines) if line.combo_id == combo.id]
        at = positions[-1] + 1 if positions else len(lines)
        lines[at:at] = added
    return True


def _apply_set_qty_combo(lines, action, index, rejected, warnings) -> None:
    """按套餐 id 改整套份数。套数乘每样一份的数量，不能把所有行都改成同一个数。

    qty 是套数不是单行数量：四人分享一套里本来就有 4 个蛋挞，改成 2 套是 8 个。
    改量按套餐定义把整套凑齐：套餐被拆散过（删了套餐里某一样、或某样份数被单独改小）时，
    缺失的商品按默认规格补回来，整套重新成立，折扣随之恢复；多出来的从后往前减。
    qty<=0 和单行一样表示删掉，整套一起删。
    """
    combo = menu_service.get_combo(str(action.combo_id)) if action.combo_id else None
    if combo is None:
        rejected.append(CartIssue(index=index, type=action.type, message=f"没有这个套餐 {action.combo_id}"))
        return
    rows = [line for line in lines if line.combo_id == combo.id]
    if not rows:
        rejected.append(CartIssue(index=index, type=action.type, message="购物车里没有这个套餐"))
        return
    qty = action.qty if action.qty is not None else 0
    if qty <= 0:
        lines[:] = [line for line in lines if line.combo_id != combo.id]
        return
    if not combo.active:
        rejected.append(CartIssue(index=index, type=action.type, message=f"{combo.name}已经下架"))
        return
    _set_combo_sets(lines, combo, qty, action.type, index, rejected, warnings, "改成")


def _apply_set_qty(lines, action, index, rejected, warnings) -> None:
    # 只有不带行标识、只给 combo_id 才表示改整套套数；同时给了 key/item_id 是定位套餐里那一行
    if action.combo_id and not action.key and not action.item_id:
        _apply_set_qty_combo(lines, action, index, rejected, warnings)
        return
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


def _apply_set_spec(lines, action, index, rejected, warnings) -> None:
    """改一行已有的规格。只改说到的那几项，其余沿用行里现在的值。

    合并规则分两种：单选规格按键覆盖，多选规格做并集。
    「换成冰的」不该顺手把顾客选的燕麦奶和大杯一起冲掉；
    「再加点可可粉」也不该把已经加的奶油顶掉，加料是累加的东西。

    改完规格指纹会变，价格也随加价变，所以不能就地改字段，
    要按新规格重造一行，再把数量并过去。新指纹撞上另一行时并数量，不留两行。
    """
    pos = _find(lines, action)
    if pos is None and action.combo_id and not action.key and not action.item_id:
        # 规格挂在每一样商品上，没有「整套的规格」。只点了套餐、没点哪一样时，
        # 套餐里恰好一行支持这个规格才落它，多行都能改就问一句，不猜也不全改。
        rows = [(pos, line) for pos, line in enumerate(lines) if line.combo_id == action.combo_id]
        combo = menu_service.get_combo(str(action.combo_id))
        label = combo.name if combo is not None else "这个套餐"
        if not rows:
            rejected.append(CartIssue(index=index, type=action.type, message="购物车里没有这个套餐里的这一项"))
            return
        spec = action.spec or {}
        supported = [(pos, line) for pos, line in rows if _supports_spec(line, spec)]
        if len(supported) != 1:
            if supported:
                names = "、".join(dict.fromkeys(line.name for _, line in supported))
                rejected.append(CartIssue(
                    index=index, type=action.type,
                    message=f"{label}里能改这个规格的有 {names}，要改哪一样？",
                ))
            else:
                rejected.append(CartIssue(
                    index=index, type=action.type, message=f"{label}里没有能改这个规格的商品",
                ))
            return
        pos = supported[0][0]
    if pos is None:
        rejected.append(CartIssue(index=index, type=action.type, message="购物车里找不到这一项"))
        return

    line = lines[pos]
    item = menu_service.get_item(line.item_id)
    if item is None:
        rejected.append(CartIssue(index=index, type=action.type,
                                  message=f"菜单里没有 {line.item_id}，这行先清掉"))
        lines.pop(pos)
        return

    groups = {group.key: group for group in item.specs}
    by_label = {group.label: group for group in item.specs}

    merged = {key: list(values) for key, values in line.spec.items()}
    touched: list[str] = []
    for key, values in (action.spec or {}).items():
        group = groups.get(key) or by_label.get(key)
        if group is None:
            # 键对不上就交给 sanitize_spec 报「未知规格」，这里不猜
            merged[key] = list(values)
            touched.append(key)
            continue
        if group.type == "multi":
            merged[group.key] = list(dict.fromkeys([*(merged.get(group.key) or []), *values]))
        else:
            merged[group.key] = list(values)
        touched.append(group.key)

    spec, notes = sanitize_spec(item, merged)
    warnings.extend(CartIssue(index=index, type=action.type, message=note) for note in notes)

    # 一项都没真改到，就当这次动作没发生，别把旧行删了换成等价的新行
    if not touched or spec == line.spec:
        rejected.append(CartIssue(index=index, type=action.type, message="规格没有变化"))
        return

    fresh = _make_line(item, spec, line.qty, line.combo_id)
    lines.pop(pos)
    _merge(lines, fresh)


def _apply_remove(lines, action, index, rejected) -> None:
    # 只有不带行标识、只给 combo_id 才表示删整套；同时给了 key/item_id 是删套餐里那一行
    if action.combo_id and not action.key and not action.item_id:
        rows = [line for line in lines if line.combo_id == action.combo_id]
        if not rows:
            rejected.append(CartIssue(index=index, type=action.type, message="购物车里没有这个套餐"))
            return
        lines[:] = [line for line in lines if line.combo_id != action.combo_id]
        return
    pos = _find(lines, action)
    if pos is None:
        rejected.append(CartIssue(index=index, type=action.type, message="购物车里找不到这一项"))
        return
    lines.pop(pos)


def _broken_combo_notes(broken: set[str]) -> list[CartIssue]:
    """套餐被拆散时说一声。不说的话，顾客只会看到总价悄悄涨了回去。"""
    notes: list[CartIssue] = []
    for combo_id in sorted(broken):
        combo = menu_service.get_combo(combo_id)
        name = combo.name if combo else combo_id
        notes.append(CartIssue(index=-1, type="combo", message=f"{name}已经拆开，这部分按原价算"))
    return notes


def execute(request: CartRequest) -> CartResult:
    lines, rejected = _rebuild(request.cart)
    warnings: list[CartIssue] = []
    checkout = False

    for index, action in enumerate(request.actions):
        if action.type == "add_item":
            _apply_add(lines, action, index, rejected, warnings)
        elif action.type == "add_combo":
            _apply_combo(lines, action, index, rejected, warnings)
        elif action.type == "set_qty":
            _apply_set_qty(lines, action, index, rejected, warnings)
        elif action.type == "set_spec":
            _apply_set_spec(lines, action, index, rejected, warnings)
        elif action.type == "remove_item":
            _apply_remove(lines, action, index, rejected)
        elif action.type == "remove_addon":
            _apply_remove_addon(lines, action, index, rejected, warnings)
        elif action.type == "clear_cart":
            lines.clear()
        elif action.type == "checkout":
            # 空车不认结账：步骤顺序决定结果，「先加一份再结账」这时车已经不空。
            # 不拦的话 checkout 会置真，模型那句「这就给你结账」直接送到顾客眼前，
            # L1-11 反复在模型口径上抖，见 docs/10 第 33 节。
            if lines:
                checkout = True
            else:
                rejected.append(CartIssue(
                    index=index, type=action.type, message="购物车还是空的，没有可以结账的东西",
                ))

    discount, broken = pricing.combo_discount(lines, menu_service.get_menu())
    if broken:
        warnings.extend(_broken_combo_notes(broken))

    return CartResult(
        cart=lines,
        totals=compute_totals(lines, discount),
        rejected=rejected,
        warnings=warnings,
        checkout=checkout,
    )
