"""本地兜底。模型不可用时接手，只认 L1 的常见说法。

这层不是给模型打补丁，是两道用途：
一是模型超时或没配 Key 时门店还能点单，二是给评测留一个规则基线，
对比「规则引擎」和「模型」在同一批用例上的准确率，这个数字面试时能讲。
"""

import re

from app.schemas import CartLine
from app.services import menu as menu_service

CN_NUM = {
    "零": 0, "一": 1, "两": 2, "二": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}

# 口语别名，长的排前面，避免「抹茶」抢在「抹茶拿铁」前面命中
ALIASES: dict[str, str] = {
    "六寸草莓奶油蛋糕": "w01", "八寸巧克力蛋糕": "w02",
    "草莓奶油蛋糕": "w01", "巧克力蛋糕": "w02",
    "香草冰淇淋": "i01", "抹茶冰淇淋": "i02", "开心果冰淇淋": "i03",
    "巧克力慕斯": "m02", "抹茶拿铁": "d03", "热可可": "d05",
    "葡式蛋挞": "t01", "提拉米苏": "c01", "草莓千层": "c02",
    "抹茶卷": "c03", "黑森林": "c04", "巴斯克": "c05",
    "柠檬挞": "t02", "苹果派": "t03", "芒果慕斯": "m01",
    "柚子慕斯": "m03", "冰美式": "d01", "拿铁": "d02",
    "气泡水": "d04", "千层": "c02", "蛋挞": "t01",
    "美式": "d01", "香草": "i01", "开心果": "i03",
    "芒果": "m01", "柚子": "m03", "可可": "d05",
    "六寸": "w01", "八寸": "w02",
}

CHECKOUT_WORDS = ("结账", "买单", "结算", "下单", "付钱")
CLEAR_WORDS = ("清空", "都删", "全删", "不要了", "重新来", "全部取消", "都去掉")
REMOVE_WORDS = ("删掉", "去掉", "删除", "退掉", "别要")
NUM = r"(?:\d+|[一二两三四五六七八九十])"
UNIT = r"(?:个|份|杯|球|块|只|盒|支|杯装)?"


def _to_int(token: str) -> int:
    if token.isdigit():
        return int(token)
    if token == "十":
        return 10
    if token.startswith("十"):
        return 10 + CN_NUM.get(token[1:], 0)
    if token.endswith("十"):
        return CN_NUM.get(token[:-1], 1) * 10
    return CN_NUM.get(token, 1)


def _qty_near(text: str, start: int, end: int) -> int:
    """在商品名前后找数量。先看前面，再看后面。"""
    before = text[max(0, start - 6) : start]
    hit = re.search(f"{NUM}{UNIT}$", before)
    if hit:
        qty = _to_int(hit.group().replace("份", "").replace("个", "").replace("杯", "").replace("球", "").replace("块", "").replace("只", "").replace("盒", "").replace("支", ""))
        return qty if qty > 0 else 1
    after = text[end : end + 4]
    hit = re.match(f"{NUM}{UNIT}", after)
    if hit:
        qty = _to_int(re.sub(UNIT, "", hit.group()))
        return qty if qty > 0 else 1
    return 1


def _match_items(text: str) -> list[tuple[str, int, int, int]]:
    """按别名从长到短扫，命中的片段从文本里挖掉，避免重复命中。"""
    rest = text
    found: list[tuple[str, int, int, int]] = []
    for alias in sorted(ALIASES, key=len, reverse=True):
        pos = rest.find(alias)
        if pos < 0:
            continue
        item = menu_service.get_item(ALIASES[alias])
        if item is None:
            continue
        qty = _qty_near(rest, pos, pos + len(alias))
        found.append((item.id, qty, pos, pos + len(alias)))
        rest = rest[:pos] + "□" * len(alias) + rest[pos + len(alias) :]
    return found


def _spec_for(item, text: str) -> dict[str, list[str]]:
    """在剩余文本里找规格词。说「不要X」「不加X」的不选。"""
    spec: dict[str, list[str]] = {}
    for group in item.specs:
        picked: list[str] = []
        for option in group.options:
            label = option.label
            if label not in text:
                continue
            if re.search(f"(不要|不加|别加|去掉){label}", text):
                continue
            if re.search(f"(换成|改成){label}", text):
                picked = [label]
                break
            picked.append(label)
        if group.type == "single" and len(picked) > 1:
            picked = picked[-1:]
        if picked:
            spec[group.key] = picked
    return spec


def parse(message: str, lines: list[CartLine]) -> tuple[list[dict], str]:
    """返回动作列表与一句回复。只处理 L1 能覆盖的说法。"""
    text = (message or "").strip()
    if not text:
        return [], "你是想加点什么？"

    actions: list[dict] = []

    if any(word in text for word in CLEAR_WORDS):
        actions.append({"type": "clear_cart"})
        return actions, "行，购物车清空了，重新点吧。"

    matched = _match_items(text)
    cleaned = text
    for _, _, start, end in sorted(matched, key=lambda row: -row[2]):
        cleaned = cleaned[:start] + "□" * (end - start) + cleaned[end:]

    # 删单与改量，指到购物车里已有的行
    by_name = {menu_service.get_item(line.item_id).name: line for line in lines if menu_service.get_item(line.item_id)}
    for line in lines:
        item = menu_service.get_item(line.item_id)
        if item is None or item.name not in text:
            continue
        tail = text[text.find(item.name) + len(item.name) :][:8]
        if any(word in text for word in REMOVE_WORDS):
            actions.append({"type": "remove_item", "key": line.key})
            matched = [row for row in matched if row[0] != item.id]
            continue
        hit = re.search(f"(改成|换成|要){NUM}", text)
        if hit or re.search(f"{NUM}{UNIT}$", tail):
            qty = _to_int(re.sub(UNIT, "", (hit.group() if hit else "").replace("改成", "").replace("换成", "").replace("要", "")) or "1")
            if not hit:
                tail_hit = re.match(f"{NUM}{UNIT}", tail)
                qty = _to_int(re.sub(UNIT, "", tail_hit.group())) if tail_hit else qty
            actions.append({"type": "set_qty", "key": line.key, "qty": qty})
            matched = [row for row in matched if row[0] != item.id]

    for item_id, qty, _, _ in matched:
        item = menu_service.get_item(item_id)
        if item is None:
            continue
        action = {"type": "add_item", "item_id": item_id, "qty": qty}
        spec = _spec_for(item, cleaned)
        if spec:
            action["spec"] = spec
        actions.append(action)

    if any(word in text for word in CHECKOUT_WORDS) and not any(
        action["type"] == "add_item" for action in actions
    ):
        actions.append({"type": "checkout"})

    if not actions:
        return [], "我这边网有点卡，也没太听清。你直接说菜名，比如「来一份提拉米苏」。"

    return actions, "我这边网有点卡，先按规则给你办了，你看看对不对。"
