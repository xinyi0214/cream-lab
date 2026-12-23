"""减加料落到哪一行。

「不要可可粉了」原话里没有商品名，模型和规则引擎都得先定行。定错的后果不是多花钱，
是把另一份顾客没提到的甜品改了规格，而且改完看不出来。所以这里宁可问一句。

定行顺序（docs/10 第 26 节）：行指纹 → 原话点到的商品且该商品只有一行 → 焦点行
→ 全车恰好一行带这个加料 → 都不成就问，不猜。

最后一步是兜底，不是首选：焦点行还在的时候直接按它办，不去别的行找。只有焦点
已经漂到别处（顾客后来改过另一行的规格）、而全车又恰好只有一行带这个加料时才用得上。
多行都带这个加料，一定是歧义，问一句「是提拉米苏那份，还是草莓千层那份」。
"""

from app.ai import fallback
from app.services import menu as menu_service


def _addon_group(item):
    """这个商品的多选组。甜品只有加料，蛋糕只有装饰，取第一组给话术用。"""
    return next((group for group in item.specs if group.type == "multi"), None)


def _has_addons(line) -> list[str]:
    """这一行身上带的所有多选选项。多个多选组合起来看，别只看第一组。"""
    item = menu_service.get_item(line.item_id)
    if item is None:
        return []
    labels: list[str] = []
    for group in item.specs:
        if group.type == "multi":
            labels.extend(line.spec.get(group.key) or [])
    return labels


def _scoped(line, action: dict) -> bool:
    """combo_id 只在套餐里找行：同一个商品单点一份、套餐里又有一份时不能串过去。"""
    combo_id = action.get("combo_id")
    return not combo_id or line.combo_id == combo_id


def _pick(action: dict, drop: list[str], lines, focus):
    """定这一行。定不下来返回 None。

    combo_id 只是行的定位条件：只在这个套餐展开的行里找。
    只给 combo_id、没点商品名时，套餐里恰好一行带这个加料才落它，多行都有仍算歧义。
    「焦点优先」不是「焦点行说什么就是什么」：焦点行得真的带这个加料才算命中，
    否则焦点已经漂到冰美式、可可粉在提拉米苏那份上时，减的会是一杯没有加料的水。
    """
    pool = [line for line in lines if _scoped(line, action)]
    if action.get("key"):
        for line in pool:
            if line.key == action["key"]:
                return line
        # 指纹过时了（那一行已经不在车里），继续往下找，不直接失败
    if action.get("item_id"):
        rows = [line for line in pool if line.item_id == action["item_id"]]
        if len(rows) == 1 and any(label in _has_addons(rows[0]) for label in drop):
            return rows[0]
    elif action.get("combo_id"):
        rows = [line for line in pool if any(label in _has_addons(line) for label in drop)]
        if len(rows) == 1:
            return rows[0]
    if focus is not None:
        if focus.key:
            for line in pool:
                if line.key == focus.key and any(label in _has_addons(line) for label in drop):
                    return line
        if focus.item_id:
            rows = [line for line in pool if line.item_id == focus.item_id]
            if len(rows) == 1 and any(label in _has_addons(rows[0]) for label in drop):
                return rows[0]
    return None


def resolve(actions: list[dict], lines, focus) -> tuple[list[dict], str, str]:
    """给没定行的 remove_addon 补上指纹。

    返回 处理后的动作、要追问的一句（没有就是空串）、日志说明。
    定不下来时丢掉这一条动作，不留半截让别人去猜。
    """
    if not any(action.get("type") == "remove_addon" for action in actions):
        return actions, "", ""

    kept: list[dict] = []
    ask = ""
    notes: list[str] = []

    for action in actions:
        if action.get("type") != "remove_addon":
            kept.append(action)
            continue

        drop = [label for label in (action.get("addons") or []) if label]
        target = _pick(action, drop, lines, focus)
        if target is not None:
            action = {**action, "key": target.key}
            kept.append(action)
            notes.append(f"{target.name} {target.key.split('|')[0]}")
            continue

        holders = [
            line for line in lines
            if _scoped(line, action) and any(label in _has_addons(line) for label in drop)
        ]
        if len(holders) == 1:
            action = {**action, "key": holders[0].key}
            kept.append(action)
            notes.append(f"{holders[0].name} {holders[0].key.split('|')[0]}")
            continue

        if holders:
            names = "、".join(line.name for line in holders[:3])
            label = drop[0] if drop else "这个料"
            ask = ask or f"{names}都加了{label}，你说的是哪一份？"
            notes.append(f"歧义未执行：{'/'.join(line.name for line in holders)}")
            continue

        # 车里没有任何一行加过这个料。别静默丢弃，也别改别的行，说清楚
        if not lines:
            ask = ask or "购物车还是空的，你是想点一份再加料吗？"
        elif action.get("combo_id"):
            combo = menu_service.get_combo(str(action.get("combo_id") or ""))
            name = combo.name if combo is not None else "这个套餐"
            ask = ask or f"{name}里没有加了{'、'.join(drop)}的行，你是想减掉哪一份的？"
        else:
            names = "、".join(line.name for line in lines[:3])
            ask = ask or f"车里{'、'.join(names)}都没加这个料，你是想改哪一份？"
        notes.append("没有行带这个加料")

    return kept, ask, "；".join(notes)


def _multi_group(item, key: str, labels: list[str]):
    """这个键对应哪个多选组。键可以是英文键，也可以是中文标签。"""
    for group in item.specs:
        if group.type != "multi":
            continue
        if key in (group.key, group.label):
            return group
        if any(label in {option.label for option in group.options} for label in labels):
            return group
    return None


def reword(actions: list[dict], message: str, lines, focus) -> tuple[list[dict], str, str]:
    """模型用并集动作表达「去掉」时，翻成减法。

    多选组的 set_spec 是合并语义：把已经在里面的项再填一遍，车一点没变，
    可模型那句 改成生日牌了 已经说出去了。原话里有否定词、要填的项又全在行里，
    就说明顾客要的是去掉，这里改成 remove_addon，连话术一起换。

    返回 动作、要替换的回复、改了什么。没改就原样返回，后两项是空的。
    """
    out: list[dict] = []
    reply = ""
    notes: list[str] = []

    for action in actions:
        spec = action.get("spec")
        if action.get("type") != "set_spec" or not isinstance(spec, dict):
            out.append(action)
            continue

        labels = [label for values in spec.values() if isinstance(values, list) for label in values]
        line = _pick(action, labels, lines, focus)
        if line is None and len(lines) == 1 and _scoped(lines[0], action):
            # 车里只有一行、模型又没给指纹时，只有这一行可能是它说的
            line = lines[0]
        item = menu_service.get_item(line.item_id) if line is not None else None
        if item is None:
            out.append(action)
            continue

        # 只在原话确实在说去掉时才动手。加项走并集是对的，不能翻。
        # 要减的是哪几项，从「原话里被否定的、这一行又真带着的」推出来：
        # 模型填的是它以为剩下的那些，未必和原话逐字对上
        negated = set(fallback._drop_addons(message, item))
        converted: dict[str, list[str]] = {}
        for key, values in spec.items():
            if not isinstance(values, list) or not values:
                continue
            group = _multi_group(item, key, values)
            if group is None:
                continue
            current = set(line.spec.get(group.key) or [])
            # 填的项有行里没有的，说明这次是真的在加，并集正合适，别翻
            if not set(values) <= current:
                continue
            allowed = {option.label for option in group.options}
            dropped = [label for label in negated if label in current and label in allowed]
            if dropped:
                converted[group.key] = dropped

        if not converted:
            out.append(action)
            continue

        dropped = [label for values in converted.values() for label in values]
        rest = {key: values for key, values in spec.items() if key not in converted}
        if rest:
            out.append({**action, "spec": rest})
        cut = {"type": "remove_addon", "key": line.key, "addons": dropped}
        if action.get("combo_id"):
            cut["combo_id"] = action["combo_id"]
        out.append(cut)
        reply = f"{line.name}去掉了{'、'.join(dropped)}"
        notes.append(f"{line.name} set_spec{converted}→remove_addon")

    return out, reply, "；".join(notes)
