"""动作校验，三道闸的前两道。

为什么放在 services 而不是 ai 层：动作执行本身也必须校验，不能只靠模型入口把关。
M3 的 ai 层直接调这里，不重复实现一份。见 ADR-0007。

第三道闸是价格不下放，落在 cart 服务里：单价只从菜单算，客户端的任何价格字段都不读。
"""

from app.schemas import MenuItem

MAX_QTY = 99


def sanitize_spec(item: MenuItem, raw: dict[str, list[str]] | None) -> tuple[dict[str, list[str]], list[str]]:
    """把规格修成合法状态。非法项回退默认值并返回说明，不静默吞掉。"""
    groups = {group.key: group for group in item.specs}
    by_label = {group.label: group for group in item.specs}
    clean: dict[str, list[str]] = {}
    notes: list[str] = []

    for key, values in (raw or {}).items():
        # 模型偶尔用中文标签当键，能对上就认，不改语义
        group = groups.get(key) or by_label.get(key)
        if group is None:
            notes.append(f"未知规格 {key}，已忽略")
            continue

        allowed = [option.label for option in group.options]
        picked = list(dict.fromkeys(label for label in values if label in allowed))
        unknown = [label for label in values if label not in allowed]
        if unknown:
            notes.append(f"{group.label} 没有 {'、'.join(unknown)}，已忽略")

        if group.type == "single":
            if len(picked) != 1:
                fallback = group.default if group.default else allowed[0]
                notes.append(f"{group.label} 需选且只选一项，已改为 {fallback}")
                picked = [fallback]
        elif group.max and len(picked) > group.max:
            notes.append(f"{group.label} 最多选 {group.max} 项，多出的已去掉")
            picked = picked[: group.max]

        clean[group.key] = picked

    for group in item.specs:
        if group.key in clean:
            continue
        if group.type == "single":
            clean[group.key] = [group.default if group.default else group.options[0].label]
        else:
            clean[group.key] = []

    return clean, notes


def check_qty(qty: int | None) -> str | None:
    """合法返回 None，不合法返回原因。"""
    if qty is None:
        return "缺少数量"
    if not isinstance(qty, int):
        return "数量必须是整数"
    if qty < 1:
        return f"数量必须大于 0，收到 {qty}"
    if qty > MAX_QTY:
        return f"单行数量不能超过 {MAX_QTY}，收到 {qty}"
    return None
