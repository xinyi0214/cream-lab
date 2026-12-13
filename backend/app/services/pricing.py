"""价格计算。单价、整元取整、套餐折扣都收在这里，别处不许自己 round。

为什么单独一个模块：单价原来在 cart 里算，套餐原价又要用同一套加法，
两处各写一遍迟早会有一处漏掉规格加价。折后价取整也一样，
放在一处才能保证购物车和套餐卡算出来的数字一致。
"""

from math import floor

from app.schemas import CartLine, Combo, Menu, MenuItem

# 折后价一律向下取整到元，不出现 87.3 这种价格，也不会比宣传的折扣贵。
# 加 EPS 是因为 50.4 这类数在二进制里可能算成 50.399999，floor 之后就少一块钱。
EPS = 1e-9


def unit_price(item: MenuItem, spec: dict[str, list[str]]) -> float:
    """基础价叠加规格与加料加价。全项目只有这一处算单价。"""
    price = item.price
    for group in item.specs:
        deltas = {option.label: option.delta for option in group.options}
        for label in spec.get(group.key, []):
            price += deltas.get(label, 0)
    return round(price, 2)


def item_kcal(item: MenuItem, spec: dict[str, list[str]]) -> float:
    """一份的热量。基础值加所有选中规格的增减，和单价同一套规格规则。"""
    kcal = item.base_kcal
    for group in item.specs:
        deltas = {option.label: option.kcal_delta for option in group.options}
        for label in spec.get(group.key, []):
            kcal += deltas.get(label, 0)
    return kcal


def floor_yuan(value: float) -> float:
    """向下取整到元。全程浮点，调用方给的都是已经 round 过两位的数。"""
    return float(floor(value + EPS))


def combo_final(list_price: float, rate: float) -> float:
    """套餐折后价。list_price 是套餐内商品按默认规格算的原价合计。"""
    return floor_yuan(list_price * rate)


def combo_list_price(combo: Combo, index: dict[str, MenuItem],
                     default_specs: dict[str, dict[str, list[str]]]) -> float:
    """按套餐定义算原价合计。默认规格的加价也算进去，和展开时保持一致。"""
    total = 0.0
    for pick in combo.items:
        item = index[pick.item_id]
        total += unit_price(item, default_specs[pick.item_id]) * pick.qty
    return round(total, 2)


def discountable_units(combo: Combo, group: list[CartLine]) -> list[float] | None:
    """从购物车里挑出可享折扣的份数，返回每份单价；齐不了套就返回 None。

    只按 item_id 匹配，不看规格：顾客把套餐里的拿铁改成冰的，仍是同一件商品，
    套餐照样成立。份数取该商品里单价最低的那几份，多出来的按原价，
    升级成大杯的部分自己承担差价，规则对所有套餐一致。

    同一套餐点两份时，展开出来的行会按规格指纹合并成 qty=2，
    所以先算出「最多能凑几套」，再按套数取份数，不然第二份就白买了。
    """
    by_item: dict[str, list[CartLine]] = {}
    for line in group:
        by_item.setdefault(line.item_id, []).append(line)

    for pick in combo.items:
        if pick.item_id not in by_item:
            return None

    sets = min(
        sum(line.qty for line in by_item[pick.item_id]) // pick.qty
        for pick in combo.items
    )
    if sets <= 0:
        return None

    picked: list[float] = []
    for pick in combo.items:
        need = pick.qty * sets
        for line in sorted(by_item[pick.item_id], key=lambda line: line.unit_price):
            take = min(need, line.qty)
            if take <= 0:
                continue
            picked.extend([line.unit_price] * take)
            need -= take
            if need == 0:
                break
    return picked


def combo_discount(lines: list[CartLine], menu: Menu) -> tuple[float, set[str]]:
    """算全部套餐的优惠合计，同时返回哪些套餐被拆散了。

    拆散的意思是购物车里还留着这个套餐的行，但已经凑不齐定义里的商品，
    优惠收回，按原价算。
    """
    total = 0.0
    broken: set[str] = set()
    for combo in menu.combos:
        if not combo.active:
            continue
        group = [line for line in lines if line.combo_id == combo.id]
        if not group:
            continue
        units = discountable_units(combo, group)
        if units is None:
            broken.add(combo.id)
            continue
        base = round(sum(units), 2)
        total += base - combo_final(base, menu.combo_discount)
    return round(total, 2), broken
