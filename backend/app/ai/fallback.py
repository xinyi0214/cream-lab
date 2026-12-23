"""本地兜底。模型不可用时接手，只认 L1 的常见说法。

这层不是给模型打补丁，是两道用途：
一是模型超时或没配 Key 时门店还能点单，二是给评测留一个规则基线，
对比「规则引擎」和「模型」在同一批用例上的准确率，这个数字面试时能讲。
"""

import re

from app.schemas import CartLine, Focus
from app.services import knowledge
from app.services import menu as menu_service

CN_NUM = {
    "零": 0, "一": 1, "两": 2, "二": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}

# 问知识的样子：带疑问词就是来问事的，不是来点单的
QUESTION_HINTS = ("吗", "？", "?", "怎么", "多少", "几点", "几时", "能不能", "可不可以",
                  "是不是", "有没有", "多久", "放多久")
# 但句子里有这些就是要点单了，哪怕带着问号
ORDER_HINTS = ("来一份", "来一个", "来一杯", "来两", "来三", "给我", "帮我加",
               "加一份", "加一杯", "点一份", "点一杯", "要一份", "要一杯", "打包一份")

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

# 「X不要了」是最常见的删单说法，但它不在 REMOVE_WORDS 里：
# 「不要」后面跟规格词时是改规格，不是删单，得看后半句才能定。
REMOVE_TAIL = ("不要", "别要", "不用", "撤掉")
SPEC_AFTER_NEG = ("糖", "冰", "热", "奶", "奶油", "甜", "可可粉", "坚果", "焦糖",
                  "肉桂", "红豆", "草莓", "棉花糖", "巧克力", "果酱", "黄油", "蛋白霜")

# 改规格的说法词。「换」和「改」单独出现也要认，顾客常说「换热的美式」这种省略句。
# 只处理购物车里已有的行，所以不会把「来一杯拿铁」误当改规格。
SPEC_INTENT = ("换成", "改成", "换个", "换", "改", "加", "再多点", "来点")

# 别名后面跟这些字，说明说的是加料不是那个商品。「可可」是热可可的别名，
# 但「可可粉」是提拉米苏的加料，两者得分开。
ADDON_TAIL = ("粉", "碎", "酱", "粒", "片", "干")

# 减加料的否定说法。前否定「不要可可粉」、后否定「可可粉不要了」都收。
# 和删单的区别只在被否定的那个词上：被否定的是加料选项就减料，是商品名就删行。
ADDON_NEG = ("不要加", "不要", "不加", "别加", "别放", "不放", "不用", "去掉", "减去", "减掉")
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


def wants_clear(text: str) -> bool:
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
        # 「可可粉」不是热可可。别名「可可」后面跟着粉、碎、酱这类字，
        # 说的是加料，不是那个商品，命中要跳过，否则「加点可可粉」会加一杯热可可。
        tail = rest[pos + len(alias) : pos + len(alias) + 1]
        if tail in ADDON_TAIL:
            continue
        item = menu_service.get_item(ALIASES[alias])
        if item is None:
            continue
        qty = _qty_near(rest, pos, pos + len(alias))
        found.append((item.id, qty, pos, pos + len(alias)))
        rest = rest[:pos] + "□" * len(alias) + rest[pos + len(alias) :]
    return found


def _tokens_of(item) -> list[str]:
    """这个商品在口语里可能被怎么叫：全名加所有指向它的别名。"""
    return [item.name] + [alias for alias, item_id in ALIASES.items() if item_id == item.id]


def _hit_token(text: str, item) -> str | None:
    """句子里最长的那次叫法。顾客说「蛋挞」，全名「葡式蛋挞」是匹配不上的。

    早先这里只用全名匹配，结果「蛋挞不要了」认不出来，被后面的加购分支
    当成新点了一份，话术说删掉了、购物车里反倒多一个。
    """
    hits = [token for token in _tokens_of(item) if token in text]
    return max(hits, key=len) if hits else None


def _is_remove(text: str, token: str) -> bool:
    """这句是在删这一样吗。看商品名后面紧跟的那几个字。

    「蛋挞不要了」算删；「拿铁不要糖」不算，那是改规格，
    认错了就把顾客想喝的饮品整行删掉，比不加更糟。
    """
    if any(word in text for word in REMOVE_WORDS):
        return True
    after = text[text.find(token) + len(token) :].lstrip()
    for head in REMOVE_TAIL:
        if after.startswith(head):
            rest = after[len(head) :]
            return not any(rest.startswith(word) for word in SPEC_AFTER_NEG)
    return False


def _addon_options(item) -> list[str]:
    """这个商品能去掉的可选东西：菜单里所有多选组的选项。

    甜品只有加料，蛋糕只有装饰，一款商品通常一组；这里取全部多选组，
    将来一款商品同时有加料和装饰也不会漏认。
    """
    labels: list[str] = []
    for group in item.specs:
        if group.type == "multi":
            labels.extend(option.label for option in group.options)
    return labels


def _addon_labels() -> list[str]:
    """菜单里出现过的全部加料名，长的排前面。"""
    labels: set[str] = set()
    for item in menu_service.get_items():
        labels.update(_addon_options(item))
    return sorted(labels, key=len, reverse=True)


def _inside_item_name(text: str, label: str, at: int) -> bool:
    """这个加料名是不是某个商品名的开头。

    「不要草莓千层」说的是删那款，不是把草莓这个加料减掉；
    「不要草莓了」后面没有「千层」，才是减加料。
    """
    tail = text[at + len(label) :]
    return any(
        item.name.startswith(label) and tail.startswith(item.name[len(label) :])
        for item in menu_service.get_items()
    )


def _drop_addons(text: str, item=None) -> list[str]:
    """这句要减哪些加料。给了 item 就只在这一行的加料里认。

    前否定「不要可可粉」和后否定「可可粉不要了」都收。只有加料名前面或后面
    紧贴否定词才算，隔开的「提拉米苏我有点不想要了」不会误判成减料。
    """
    labels = _addon_options(item) if item is not None else _addon_labels()
    found: list[str] = []
    for label in labels:
        at = text.find(label)
        while at >= 0:
            if not _inside_item_name(text, label, at):
                before = text[max(0, at - len("不要加")) : at]
                after = text[at + len(label) : at + len(label) + len("不要加")]
                if any(before.endswith(neg) for neg in ADDON_NEG) or any(
                    after.startswith(neg) for neg in ADDON_NEG
                ):
                    found.append(label)
                    break
            at = text.find(label, at + 1)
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


def _looks_like_qty(text: str) -> bool:
    """这句里有没有「一份」「两杯」这种数量加单位。

    有数量就是加购或改量，不能当改规格处理。早先只看得到「加点可可粉」里的
    「加」，把「再来一杯拿铁」也当成改规格，会把加一份办成改规格，反而不加。
    """
    return re.search(fr"{NUM}\s*(?:个|份|杯|球|块|只|盒|支)", text) is not None


def _spec_change(item, text: str) -> dict[str, list[str]] | None:
    """这句是在改这一样的规格吗。只在有明确改法词时才认。

    「换成冰的」「加点可可粉」算；没有改法词的一律不算，
    规则引擎认不准的时候宁可不动购物车，也不要凭空改一样东西的规格。
    """
    if not any(word in text for word in SPEC_INTENT):
        return None
    return _spec_for(item, text) or None


def _drop_single(item, line, text: str) -> tuple[dict[str, list[str]] | None, str]:
    """单选组的「不要X」。单选不能空着，所以只能落成同组的另一个值。

    能落成默认值就直接改：「不要大杯了」是换成中杯。
    要去掉的正好是默认值就没有默认可回，这时候只能问一句换哪个，
    不能把「这份默认就是冰的」当成已经办了。
    """
    spec: dict[str, list[str]] = {}
    conflicts: list[str] = []
    for group in item.specs:
        if group.type != "single":
            continue
        current = list(line.spec.get(group.key) or [])
        for option in group.options:
            label = option.label
            if label not in current or label not in text:
                continue
            if not re.search(
                f"(不要|不加|别加|去掉|不用){label}|{label}(不要|不用|去掉|不加|别加)", text
            ):
                continue
            default = group.default
            others = [other.label for other in group.options if other.label != label]
            if default and default != label:
                spec[group.key] = [default]
            elif others:
                conflicts.append(f"这份默认就是{label}，要换成{'还是'.join(others[:2])}？")
    return (spec or None), "；".join(conflicts)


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
    """纯指代句。认出就返回 (动作, 回复)，认不出返回 None 交给后面的常规解析。

    话里点了套餐名就不算纯指代，哪怕带着「再来一份」：那是在点那个套餐，
    不能拿焦点顶替。这条必须排在取目标前面，否则断网时会点成焦点里的套餐。
    """
    wants_remove = any(word in text for word in ANAPHORA_REMOVE)
    wants_add = any(word in text for word in ANAPHORA_ADD)
    if not (wants_add or wants_remove):
        return None
    if _match_combo(text) is not None:
        return None

    # 焦点是整套套餐：「再来一份」「一样的」加的是整套，不是展开后的第一行。
    # 用 add_combo 让服务端自己展开；加几套就发几条动作，折扣按套数照常算。
    # 套餐已经不在车里时问一句，别顺着「整车只有一行」把别的行当焦点。
    if focus is not None and focus.combo_id:
        combo = menu_service.get_combo(focus.combo_id)
        alive = any(line.combo_id == focus.combo_id for line in lines)
        if not alive:
            if not lines:
                return [], "购物车还是空的，你说的是哪一样？直接报名字就行。"
            names = "、".join(line.name for line in lines[:3])
            return [], f"你说的「那个」我不太确定，是{names}里的哪一样？"
        if wants_remove and combo is not None:
            return [{"type": "remove_item", "combo_id": combo.id}], f"好，{combo.name}去掉了。"
        if wants_add and combo is not None:
            hit = re.search(f"再(?:来|要|加|补)?({NUM}){UNIT}", text)
            qty = max(_to_int(hit.group(1)) if hit else 1, 1)
            return (
                [{"type": "add_combo", "combo_id": combo.id} for _ in range(qty)],
                f"好，{combo.name}再来{qty}份。",
            )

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
    qty = max(qty, 1)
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


def _member_combo(combo, focus, item_id: str, lines: list[CartLine]):
    """这句说的商品属于套餐时返回那个套餐：点名套餐优先，其次焦点套餐。

    只认车里真有这个套餐行的情况。点了套餐名但车里没有那套，仍按原流程加套餐。
    改规格、减料、删单落到这一行时，按套餐里那一行办，不碰单点的同名行。
    """
    cid = combo.id if combo is not None else (
        focus.combo_id if focus is not None and focus.combo_id else None
    )
    if not cid:
        return None
    target = menu_service.get_combo(cid)
    if target is None or not any(pick.item_id == item_id for pick in target.items):
        return None
    if not any(line.item_id == item_id and line.combo_id == cid for line in lines):
        return None
    return target


def _acts_on_combo(action: dict, combo_id: str) -> bool:
    """这个动作是不是落在指定套餐的行上。套餐行指纹第二段就是 combo_id。"""
    if action.get("combo_id") == combo_id:
        return True
    key = action.get("key")
    parts = str(key).split("|") if key else []
    return len(parts) > 1 and parts[1] == combo_id


def parse(message: str, lines: list[CartLine], focus: Focus | None = None) -> tuple[list[dict], str]:
    """返回动作列表与一句回复。只处理 L1 能覆盖的说法，外加纯指代与套餐。"""
    text = (message or "").strip()
    if not text:
        return [], "你是想加点什么？"

    actions: list[dict] = []
    ask = ""

    # 先认「来问事」的句子，再认点单。顺序反了会出事：
    # 「提拉米苏放到明天还能吃吗」里有商品名，按点单走就会真给顾客加一份。
    # 带了「来一份」「给我」这类下单词的不算问句，照常走后面的流程。
    if not any(word in text for word in ORDER_HINTS) and any(word in text for word in QUESTION_HINTS):
        asked = knowledge.match(text)
        if asked is not None:
            return [], asked["a"]

    # 指代要排在清空判定前面：「那个不要了」整句含「不要了」，先让指代认领掉
    matched = _match_items(text)
    if not matched:
        handled = _anaphora(text, lines, focus)
        if handled is not None:
            return handled

    if wants_clear(text):
        actions.append({"type": "clear_cart"})
        return actions, "行，购物车清空了，重新点吧。"

    # 套餐排在清空后面、删改前面。套餐名里没有商品别名，不会和上面的匹配打架
    combo = _match_combo(text)
    combo_add: dict | None = None
    if combo is not None:
        alive = any(line.combo_id == combo.id for line in lines)
        # 点了套餐名说要删/改套数，是对车里那套套餐下指令，不能再顺手加一套
        if not matched and _is_remove(text, combo.name):
            if not alive:
                return [], f"购物车里没有{combo.name}，要给你点一份吗？"
            return [{"type": "remove_item", "combo_id": combo.id}], f"好，{combo.name}去掉了。"
        qty_hit = re.search(f"(?:改成|换成|调成)({NUM})", text)
        if not matched and qty_hit is not None:
            qty = max(_to_int(qty_hit.group(1)), 1)
            if alive:
                return (
                    [{"type": "set_qty", "combo_id": combo.id, "qty": qty}],
                    f"好，{combo.name}改成{qty}份。",
                )
        combo_add = {"type": "add_combo", "combo_id": combo.id}

    # 没点商品名、只在改套餐里某一样的规格/减料时，靠这个套餐找唯一能改的那行
    scope_combo = combo
    if scope_combo is None and focus is not None and focus.combo_id:
        scope_combo = menu_service.get_combo(focus.combo_id)

    cleaned = text
    for _, _, start, end in sorted(matched, key=lambda row: -row[2]):
        cleaned = cleaned[:start] + "□" * (end - start) + cleaned[end:]

    # 删单与改单，指到购物车里已有的行
    for line in lines:
        item = menu_service.get_item(line.item_id)
        if item is None:
            continue
        token = _hit_token(text, item)
        if token is None:
            continue
        member = _member_combo(combo, focus, line.item_id, lines)
        if member is not None and line.combo_id != member.id:
            # 点名或焦点是套餐里的这一样，只动套餐里那一行，不动单点的同名行
            continue
        combo_field = {"combo_id": line.combo_id} if member is not None and line.combo_id else {}
        # 减加料排在删单前面：「提拉米苏不要红豆」里红豆是加料，不是要删整行。
        # 定行交给 addon.resolve，这里只给「减什么」，不猜是哪一行。
        drops = _drop_addons(text, item)
        if drops:
            actions.append({"type": "remove_addon", "addons": drops, **combo_field})
            matched = [row for row in matched if row[0] != item.id]
            continue
        tail = text[text.find(token) + len(token) :][:8]
        if _is_remove(text, token):
            actions.append({"type": "remove_item", "key": line.key})
            matched = [row for row in matched if row[0] != item.id]
            continue
        # 改规格排在改量前面。有数量词的是加购或改量，不能当改规格，
        # 所以先确认这句里没有「一份」「两杯」这类数量。
        if not _looks_like_qty(text):
            change = _spec_change(item, text)
            # 单选组的「不要大杯了」不带换法词，_spec_change 认不出来，单独走一条；
            # 两句都是改这一行时合起来发，别让「不要大杯，要热的」只改了一半
            drop_spec, drop_ask = _drop_single(item, line, text)
            if change or drop_spec:
                actions.append(
                    {"type": "set_spec", "key": line.key,
                     "spec": {**(change or {}), **(drop_spec or {})}, **combo_field}
                )
                matched = [row for row in matched if row[0] != item.id]
                continue
            ask = ask or drop_ask
        hit = re.search(f"(改成|换成|要){NUM}", text)
        if hit or re.search(f"{NUM}{UNIT}$", tail):
            qty = _to_int(re.sub(UNIT, "", (hit.group() if hit else "").replace("改成", "").replace("换成", "").replace("要", "")) or "1")
            if not hit:
                tail_hit = re.match(f"{NUM}{UNIT}", tail)
                qty = _to_int(re.sub(UNIT, "", tail_hit.group())) if tail_hit else qty
            actions.append({"type": "set_qty", "key": line.key, "qty": qty})
            matched = [row for row in matched if row[0] != item.id]

    # 没点商品名的减料：「不要可可粉了」。给不给 key 都行，定行统一交给 addon.resolve，
    # 车里为空也照说，好过回一句「没听清」。点了套餐或焦点是套餐时限定在那个套餐里。
    if not actions and not matched:
        drops = _drop_addons(text)
        if drops:
            action = {"type": "remove_addon", "addons": drops}
            if scope_combo is not None:
                action["combo_id"] = scope_combo.id
            actions.append(action)

    # 焦点是套餐时，没点名商品/套餐的改量、删套餐要落到整套上，
    # 不能顺着第一行只改/只删展开后的一样。
    if not actions and not matched and lines and focus is not None and focus.combo_id:
        focused_combo = menu_service.get_combo(focus.combo_id)
        rows = [line for line in lines if line.combo_id == focus.combo_id]
        if focused_combo is not None and rows:
            qty_hit = re.search(f"(?:改成|换成|调成)({NUM})", text)
            if qty_hit is not None:
                qty = max(_to_int(qty_hit.group(1)), 1)
                return (
                    [{"type": "set_qty", "combo_id": focused_combo.id, "qty": qty}],
                    f"好，{focused_combo.name}改成{qty}份。",
                )
            if any(word in text for word in ("整套", "整个套餐", "这个套餐", "那个套餐")) and any(
                word in text for word in ("不要", "删", "去掉", "退掉", "别要")
            ):
                return (
                    [{"type": "remove_item", "combo_id": focused_combo.id}],
                    f"好，{focused_combo.name}去掉了。",
                )

    # 没有商品名时，靠焦点或单车定位那一行，再看这句是改规格还是改量。
    # 早先这里只认带商品名的句子，顾客说「换成冰的」「改成三份」都答不上来，
    # 模型那边一旦也没给 tool_call，整句会退化成「你是想加一份还是改点什么」。
    if not actions and not matched and lines:
        # 焦点是套餐或点了套餐名、没点商品名：套餐里恰好一行能改这个规格才落它，多行都能改就问
        scoped_rows = [
            line for line in lines
            if scope_combo is not None and line.combo_id == scope_combo.id
        ]
        if scoped_rows and not _looks_like_qty(text):
            hits = []
            for line in scoped_rows:
                item = menu_service.get_item(line.item_id)
                if item is None:
                    continue
                change = _spec_change(item, text)
                drop_spec, _drop_ask = _drop_single(item, line, text)
                if change or drop_spec:
                    hits.append((line, {**(change or {}), **(drop_spec or {})}))
            if len(hits) == 1:
                line, spec = hits[0]
                actions.append({"type": "set_spec", "key": line.key, "spec": spec,
                                "combo_id": line.combo_id})
            elif len(hits) > 1:
                names = "、".join(line.name for line, _ in hits)
                return [], f"{scope_combo.name}里能改的有 {names}，要改哪一样？"
        target = _resolve_target(lines, focus)
        if not actions and target is not None:
            item = menu_service.get_item(target.item_id)
            if item is not None and not _looks_like_qty(text):
                change = _spec_change(item, text)
                # 没点名商品、只说要去的那个选项：比如焦点那杯大杯美式说「不要大杯了」
                drop_spec, drop_ask = _drop_single(item, target, text)
                if change or drop_spec:
                    action = {"type": "set_spec", "key": target.key,
                              "spec": {**(change or {}), **(drop_spec or {})}}
                    if target.combo_id:
                        action["combo_id"] = target.combo_id
                    actions.append(action)
                ask = ask or drop_ask
        if not actions:
            qty_hit = re.search(f"(?:改成|换成|调成)({NUM})", text)
            if qty_hit:
                target = _resolve_target(lines, focus)
                if target is not None:
                    actions.append(
                        {"type": "set_qty", "key": target.key, "qty": _to_int(qty_hit.group(1))}
                    )

    # 点名套餐但这一句是改车里那套里的某一样：已经落到那一行了，不再顺手加一套
    if combo_add is not None and not any(
        _acts_on_combo(action, combo_add["combo_id"]) for action in actions
    ):
        actions.insert(0, combo_add)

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
        # 单选组要去掉的就是默认值，没有默认可回，只能问一句换哪个。
        # 这句要排在知识库前面：它不是知识问答，是这一单没定下来。
        if ask:
            return [], ask
        # 知识库里有固定口径的，直接答，别让顾客在断网时连营业时间都问不到。
        # 只有在没匹配到任何商品、也没产生动作时才走这里，不会抢点单的话。
        hit = knowledge.match(text)
        if hit is not None:
            return [], hit["a"]
        # 过敏的问题不给答案只给指引。规则引擎靠正则挑不出安全的菜，
        # 编一个错的比不答严重得多，这类问题宁可直接说办不了。
        if "过敏" in text or "不耐" in text:
            return [], "过敏的事得看菜单上标的过敏原，网好一点我帮你筛。要是比较严重，到店再让店员核一遍。"
        return [], "我这边网有点卡，也没太听清。你直接说菜名，比如「来一份提拉米苏」。"

    if combo is not None and any(action.get("type") == "add_combo" for action in actions):
        return actions, f"我这边网有点卡，先按规则给你点了{combo.name}，你看看对不对。"

    return actions, "我这边网有点卡，先按规则给你办了，你看看对不对。"
