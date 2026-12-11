"""本地兜底。模型不可用时接手，只认 L1 的常见说法。

这层不是给模型打补丁，是两道用途：
一是模型超时或没配 Key 时门店还能点单，二是给评测留一个规则基线，
对比「规则引擎」和「模型」在同一批用例上的准确率，这个数字面试时能讲。
"""

import re

from app.schemas import CartLine, Focus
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
    # 烘焙与咸点
    "杏仁可颂": "b02", "巧克力可颂": "b03", "原味可颂": "b01",
    "肉桂卷": "b04", "可颂": "b01",
    "火腿芝士三明治": "s01", "鸡蛋沙拉三明治": "s02", "烟熏三文鱼三明治": "s03",
    "三文鱼三明治": "s03", "洛林咸派": "s04", "咸派": "s04", "三明治": "s01",
    # 布丁泡芙
    "巧克力闪电泡芙": "p04", "闪电泡芙": "p04", "奶油泡芙": "p03", "泡芙": "p03",
    "焦糖布丁": "p01", "抹茶布丁": "p02", "布丁": "p01",
    # 果茶
    "柠檬蜂蜜茶": "e04", "柚子气泡茶": "e02", "百香果气泡": "e03", "蜜桃乌龙": "e01",
    # 饼干
    "抹茶夹心饼干": "g04", "巧克力豆饼干": "g02", "雪球饼干": "g03",
    "曲奇罐": "g01", "曲奇": "g01",
    # 儿童款
    "儿童热可可": "n04", "迷你草莓杯": "n02", "小熊布丁": "n01", "牛奶小方": "n03",
}

# 套餐别名。排序靠长度，所以「双人下午茶」永远比「下午茶」先命中。
# 只说「下午茶」没说是几人的，按单人办并在话术里点明，比反问一句更省事。
COMBO_ALIASES: dict[str, str] = {
    "单人下午茶": "cb1", "双人下午茶": "cb2",
    "咸点早午餐": "cb3", "四人分享": "cb4",
    "儿童套餐": "cb5", "小朋友套餐": "cb5", "儿童餐": "cb5",
    "下午茶": "cb1", "早午餐": "cb3", "早餐套餐": "cb3",
}

CHECKOUT_WORDS = ("结账", "买单", "结算", "下单", "付钱")
# 「不要了」不能单独当清空词，否则「那个不要了」会把整车清掉。整车语义必须有「都/全/其他」兜着，
# 或者整句话就是一句光杆的「不要了」。踩过一次，见 DEVELOPMENT_LOG 问题 25。
CLEAR_STRICT = ("都删", "全删", "都去掉", "都不要", "全都不要", "全部取消", "清空", "重新来", "其他都")
CLEAR_BARE = ("不要了", "都删了", "全都不要了", "算了", "重来")
REMOVE_WORDS = ("删掉", "去掉", "删除", "退掉", "别要")
NUM = r"(?:\d+|[一二两三四五六七八九十])"
UNIT = r"(?:个|份|杯|球|块|只|盒|支|杯装)?"

# 纯指代说法。这些句子本身不含商品名，必须靠焦点或购物车解。
# 顺序无关，判定用「包含」，所以长词不会被短词挡住。
ANAPHORA_ADD = (
    "再来一个", "再来一份", "再来一杯", "再来一球", "再要一个", "再要一份",
    "还要一个", "再加一个", "再一个", "再来", "一样的", "同样的", "跟刚才一样",
)
ANAPHORA_REMOVE = (
    "那个不要", "这个不要", "那个去掉", "这个去掉", "那个删了", "这个删了",
    "把它删", "删了它", "那个不想要", "那个别要",
)


def _wants_clear(text: str) -> bool:
    """整车清空判定。宁严勿宽：误清空比没清空严重得多。"""
    if any(word in text for word in CLEAR_STRICT):
        return True
    bare = re.sub(r"[，。！？、,.!?～~\s]", "", text)
    return bare in CLEAR_BARE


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


def _resolve_target(lines: list[CartLine], focus: Focus | None) -> CartLine | None:
    """「那个」是哪一行。定不下来就返回 None，由调用方去问，不许猜。

    优先级：指纹 > 商品 id 且该商品只有一行 > 整车只有一行。
    """
    if focus is not None:
        if focus.key:
            for line in lines:
                if line.key == focus.key:
                    return line
        if focus.item_id:
            rows = [line for line in lines if line.item_id == focus.item_id]
            if len(rows) == 1:
                return rows[0]
    if len(lines) == 1:
        return lines[0]
    return None


def _anaphora(text: str, lines: list[CartLine], focus: Focus | None):
    """纯指代句。认出就返回 (动作, 回复)，认不出返回 None 交给后面的常规解析。"""
    wants_remove = any(word in text for word in ANAPHORA_REMOVE)
    wants_add = any(word in text for word in ANAPHORA_ADD)
    if not (wants_add or wants_remove):
        return None

    target = _resolve_target(lines, focus)
    if target is None:
        if not lines:
            return [], "购物车还是空的，你说的是哪一样？直接报名字就行。"
        names = "、".join(line.name for line in lines[:3])
        return [], f"你说的「那个」我不太确定，是{names}里的哪一样？"

    if wants_remove:
        return [{"type": "remove_item", "key": target.key}], f"好，{target.name}去掉了。"

    hit = re.search(f"再(?:来|要|加|补)?({NUM}){UNIT}", text)
    qty = _to_int(hit.group(1)) if hit else (focus.qty if focus and focus.qty else 1)
    if qty < 1:
        qty = 1
    return (
        [{"type": "add_item", "item_id": target.item_id, "qty": qty, "spec": target.spec}],
        f"好，{target.name}再来{qty}{target.unit}。",
    )


def _match_combo(text: str):
    """在话里找套餐名。找不到返回 None。"""
    for alias in sorted(COMBO_ALIASES, key=len, reverse=True):
        if alias in text:
            combo = menu_service.get_combo(COMBO_ALIASES[alias])
            if combo is not None:
                return combo
    return None


def parse(message: str, lines: list[CartLine], focus: Focus | None = None) -> tuple[list[dict], str]:
    """返回动作列表与一句回复。只处理 L1 能覆盖的说法，外加纯指代与套餐。"""
    text = (message or "").strip()
    if not text:
        return [], "你是想加点什么？"

    actions: list[dict] = []

    # 指代要排在清空判定前面：「那个不要了」整句含「不要了」，先让指代认领掉
    matched = _match_items(text)
    if not matched:
        handled = _anaphora(text, lines, focus)
        if handled is not None:
            return handled

    if _wants_clear(text):
        actions.append({"type": "clear_cart"})
        return actions, "行，购物车清空了，重新点吧。"

    # 套餐排在清空后面、删改前面。套餐名里没有商品别名，不会和上面的匹配打架
    combo = _match_combo(text)
    if combo is not None:
        actions.append({"type": "add_combo", "combo_id": combo.id})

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
        # 过敏的问题不给答案只给指引。规则引擎靠正则挑不出安全的菜，
        # 编一个错的比不答严重得多，这类问题宁可直接说办不了。
        if "过敏" in text or "不耐" in text:
            return [], "过敏的事得看菜单上标的过敏原，网好一点我帮你筛。要是比较严重，到店再让店员核一遍。"
        return [], "我这边网有点卡，也没太听清。你直接说菜名，比如「来一份提拉米苏」。"

    if combo is not None:
        return actions, f"我这边网有点卡，先按规则给你点了{combo.name}，你看看对不对。"

    return actions, "我这边网有点卡，先按规则给你办了，你看看对不对。"
