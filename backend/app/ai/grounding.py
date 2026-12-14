"""动作落地前的二次校验：顾客到底有没有点这一样。

模型会说一套做一套。评测抓到这么一条：顾客点的是菜单上没有的榴莲千层，
模型嘴上说菜单里没有、建议换草莓千层，动作里却给了草莓千层。
这条会真花钱，比答不上严重，提示词压不住，只能在执行前按原话核一遍。

两条判据，任一成立就丢掉这一批加购：

一、原话里点了菜单上没有的东西，动作加的却是另一样。做法是把虚词、分类词、
   标签、过敏原、规格词从原话里抠掉，剩下的字串里带生字，才算顾客点了个不存在的东西。
   抠词表和认字表都从 menu.json 现取，后台加新品、改规格、下架都不用改这里。

二、回复自己承认没有这一款、已经下架或卖完了，动作却加了别的东西。
   这条兜住下架商品被悄悄替换的情形，那时原话里的名字是真的，第一条判不出来。

三、顾客这一句是在问，不是在点。问内容、问价、问份量都算。
   这条兜住「双人下午茶里有什么」：名字是真的、库存也有，前两条都判不出来，
   但顾客只想听里面有什么，动作却把整个套餐加进了车。判据里明示下单词优先，
   「提拉米苏含酒精吗，给我来一份」照常加购。

为什么不一刀切「动作必须点出商品名」：顾客会说随便来一份、来点不甜的、
再来一个，这些本来就不点名字，拦掉会把正常的推荐和指代一起打死。
只在顾客确实说了某个不存在的东西时动手，误伤面最小。见 docs/10 第 23 节。
"""

import re
from difflib import SequenceMatcher

from app.ai import fallback
from app.schemas import CartIssue
from app.services import knowledge as knowledge_service
from app.services import menu as menu_service

# 顾客点单时用的泛称，不是商品名。不提这类词就没法判断他在点哪一款，
# 但它们也不该被当成一个不存在的商品，所以整词抠掉。
CATEGORY_WORDS = (
    "甜点", "甜品", "甜食", "点心", "小吃", "零食", "主食", "咸点",
    "饮料", "饮品", "喝的", "吃的", "咖啡", "奶茶", "果茶", "茶饮",
    "面包", "蛋糕", "冰淇淋", "冰激凌", "雪糕", "套餐", "下午茶",
    "早饭", "早饭套餐", "早餐", "午餐", "晚餐", "夜宵", "伴手礼",
)

# 点单、问价、忌口这些说法里的虚词。单个字直接抠，遇到菜单名里出现过的字
# 会自动跳过，见 _filler_chars，免得把开心果的「开」抠掉。
FILLER = (
    "零一二三四五六七八九十百千万亿两半几多少块元角份个杯瓶罐盒盘碗袋支只张片串位人"
    "的了吧呢吗啊呀哦嗯嘛哈啦呗就都也还再和跟与及或者来去要点加给帮请麻烦"
    "不没别太很更最比较想吃喝拿上下打外带堂食这那它我你您他她咱们是有在说问看"
    "试换做能可会以把被让对从到为着过起开前进出里间中旁大概左右以内之下第每各"
    "些顿桌台坐等先再还才马上立刻麻烦谢谢谢好行成嗯哎诶喂请问一下一次一点"
    "今明昨早晚午上下天周星期月年号日时点分秒改删清退买贵便宜算配结账单结"
    "然后直接付款刷现金微信扫码下单外卖配送自取预约订带"
)

# 句子里没给商品，但明显是让店里挑的说法。这些话不该触发校验。
VAGUE = (
    "随便", "都行", "都可以", "你定", "你看着", "看着办", "推荐", "随便来",
    "随便配", "来点", "有什么", "哪个好", "卖的好的", "招牌", "第一个",
    "这个", "那个", "它", "就这个", "要了", "再来一个", "一样来", "配一桌",
    "重新", "算了", "重来", "配一配", "配一桌",
)

# 回复里承认缺货、下架的说法。只是「没有酒精」这种配料否定的不算，
# 所以只认带上下文的整句说法。
ABSENT = (
    "菜单里没有", "菜单上没有", "菜单里没这", "我们没有", "店里没有", "今天没有",
    "暂时没有", "这款没有", "没有这款", "没有这一款", "已经下架", "已下架",
    "卖完了", "卖光了", "不卖了", "点不了", "做不了", "缺货", "没上架",
)

# 有这些词才说明顾客是在点单，不是纯提问。缺货判据只在点单句上生效，
# 免得把「有没有不加糖的」这种问句后面的推荐动作误拦。
ORDER_WORDS = ("来一", "来个", "来份", "来点", "要一", "要个", "点一", "点个",
               "给我", "帮我", "加一", "加份", "上一", "打包")

# 问句特征。这一句在问一件事，就只该回答，不该顺手加购。
# 表里既收疑问语气，也收问内容、问价、问份量的说法：
# 「双人下午茶里有什么」问成员，「双人下午茶多少钱」问价，「几个人吃」问份量。
# 复用 fallback 已有的那套，避免同一个问题在两层各定义一遍还越走越偏。
QUESTION = tuple(dict.fromkeys(
    (*fallback.QUESTION_HINTS, "什么", "啥", "哪些", "哪几", "几个", "几人", "几份",
     "含不含", "什么味", "怎么样", "多少钱")
))

CJK = re.compile(r"[\u4e00-\u9fa5]+")


def closest(name: str):
    """菜单里最接近的一款。找不到就不硬凑，返回 None。"""
    best, score = None, 0.0
    for item in menu_service.get_items():
        ratio = SequenceMatcher(None, name, item.name).ratio()
        if ratio > score:
            best, score = item, ratio
    return best if score >= 0.4 else None


def _loose_words() -> set[str]:
    """整句抠掉的词。分类泛称、口语说法、套餐名这类，抠掉不会伤到商品名。"""
    menu = menu_service.get_menu()
    words: set[str] = set(CATEGORY_WORDS) | set(VAGUE)
    for category in menu.categories:
        words.add(category.name)
    for combo in menu.combos:
        words.add(combo.name)
    for alias in fallback.COMBO_ALIASES:
        words.add(alias)
    return words


def _prose_words() -> set[str]:
    """标签、过敏原、规格词。这些会出现在商品名里，比如芒果、草莓、可可粉，
    只能当独立词抠，见 _strip 的贴着不抠规则。"""
    words: set[str] = set()
    for item in menu_service.get_items():
        words.update(item.tags)
        words.update(item.allergens)
        for group in item.specs:
            words.add(group.label)
            for option in group.options:
                words.add(option.label)
    return words


def _item_names() -> set[str]:
    """商品全名。先整名抠掉，免得一个真商品名把后面的话一起裹进生字串。

    来份提拉米苏然后直接付款，不抠提拉米苏就会把它和「然后直接付款」连成一串，
    整串都算成顾客现编的商品名，连正常加购也一起拦了。
    别名不抠：千层是草莓千层的别名，抠掉就抓不住榴莲千层。
    """
    return {item.name for item in menu_service.get_items()}


def _menu_chars() -> set[str]:
    """菜单名和别名用过的字。用来判断一个字该不该当虚词抠掉。

    菜单名里出现过的字一律不抠，否则开心果会被抠成心果、三文鱼会被抠成文鱼。
    这张表只认菜单，不认知识库，认了知识库几乎所有常用字都会漏抠。
    """
    chars: set[str] = set()
    for item in menu_service.get_items():
        chars.update(item.name)
    for alias in fallback.ALIASES:
        chars.update(alias)
    return chars


def _known_chars() -> set[str]:
    """门店认得出来的字：菜单名用过的，加上知识库话术里用过的。

    认字表只看菜单太窄，顾客说发票、团建、预约这些也会被当成商品名；
    知识库是本店自己的底稿，里面出现过的字说明它是门店日常说法。
    顾客现编的商品名只要带一个两边都没有的字，就漏不掉，
    比如榴莲、班戟、脏脏包里的榴和莲、戟、脏。
    """
    chars = _menu_chars()
    for item in menu_service.get_items():
        chars.update(item.desc or "")
        chars.update(item.ingredients or "")
    for category in menu_service.get_menu().categories:
        chars.update(category.intro or "")
    for entry in knowledge_service.entries():
        for field in ("q", "a", "k"):
            value = entry.get(field)
            if isinstance(value, list):
                chars.update("".join(str(token) for token in value))
            elif isinstance(value, str):
                chars.update(value)
    return chars


def _filler_chars(known: set[str]) -> set[str]:
    """虚词单字。菜单名里出现过的字一律不抠，否则开心果会被抠成心果。"""
    return {char for char in FILLER if char not in known}


def _is_cjk(char: str) -> bool:
    return bool(char) and "\u4e00" <= char <= "\u9fa5"


def _strip(text: str, words: set[str], standalone_only: bool = False) -> str:
    """整词抠掉，长的先抠，避免短词把长词切碎。

    standalone_only 打开时，夹在更长的中文串里的不抠。芒果既是过敏原也是
    商品名的一部分，要一份芒果班戟里的芒果不能单独抠掉，否则只剩班戟，
    追问时说得没头没脑，而且芒果还是芒果慕斯的别名，会把替换当成顾客自己点的。
    """
    for word in sorted(words, key=len, reverse=True):
        if len(word) < 2:
            continue
        start = 0
        while True:
            at = text.find(word, start)
            if at < 0:
                break
            if standalone_only:
                before = text[at - 1] if at > 0 else ""
                after = text[at + len(word)] if at + len(word) < len(text) else ""
                if _is_cjk(before) or _is_cjk(after):
                    start = at + 1
                    continue
            text = text[:at] + "□" * len(word) + text[at + len(word):]
            start = at + len(word)
    return text


def _mentions(message: str) -> list[str]:
    """原话里点了但菜单上没有的东西。

    先整词抠掉分类词、标签、过敏原、规格词和口语说法，再把虚词单字抠掉，
    剩下的连续中文串里只要带了菜单没用过的字，就认定顾客点了一个不存在的商品。
    全是菜单里出现过的字就不算，比如「来个慕斯」只是在说要慕斯这类。
    """
    known = _known_chars()
    text = _strip(message, _item_names())
    text = _strip(text, _loose_words())
    text = _strip(text, _prose_words(), standalone_only=True)
    filler = _filler_chars(_menu_chars())
    text = "".join("□" if (char in filler or not _is_cjk(char)) else char for char in text)

    found: list[str] = []
    for run in CJK.findall(text):
        if len(run) < 2:
            continue
        if any(char not in known for char in run):
            found.append(run)
    return found


def _orders(message: str) -> bool:
    return any(word in message for word in ORDER_WORDS)


def _asking(message: str) -> bool:
    """这一句是在问，不是在下单。

    明示下单词优先：「提拉米苏含酒精吗，给我来一份」既问又点，按点单办，
    这是 L4-16 的期望。没有下单词、只有问法的，一律只回答不动车，
    比如「双人下午茶里有什么」「双人下午茶多少钱」「双人下午茶几个人吃」。
    提示词压不住这条：模型答对了里面有什么，还是顺手把套餐加了进去。
    """
    if any(word in message for word in fallback.ORDER_HINTS):
        return False
    return any(word in message for word in QUESTION)


def _vague(message: str) -> bool:
    """顾客没点具体东西，让店里挑。这种句子后面的推荐动作不能被缺货判据拦掉。"""
    return any(word in message for word in VAGUE)


def _named(action: dict, message: str) -> bool:
    """这一样在原话里被点过没有。名字、别名、套餐名都算。"""
    kind = action.get("type")
    if kind == "add_combo":
        combo = menu_service.get_combo(str(action.get("combo_id") or ""))
        if combo is None:
            return False
        names = [combo.name] + [alias for alias, cid in fallback.COMBO_ALIASES.items() if cid == combo.id]
    else:
        item = menu_service.get_item(str(action.get("item_id") or ""))
        if item is None:
            return False
        names = [item.name] + [alias for alias, iid in fallback.ALIASES.items() if iid == item.id]
    return any(name and name in message for name in names)


def _absent(reply: str | None) -> bool:
    return any(phrase in (reply or "") for phrase in ABSENT)


def _ask(mention: str) -> str:
    guess = closest(mention)
    if guess is not None:
        return f"菜单里没有{mention}，最接近的是{guess.name}，要换成这个吗？"
    return f"菜单里没有{mention}，要不要看看别的？"


def _label(action: dict) -> str:
    """动作指的是哪一样，给追问用。"""
    if action.get("type") == "add_combo":
        combo = menu_service.get_combo(str(action.get("combo_id") or ""))
        return combo.name if combo is not None else "这一款"
    item = menu_service.get_item(str(action.get("item_id") or ""))
    return item.name if item is not None else "这一款"


def check(actions: list[dict], message: str, reply: str) -> tuple[list[dict], list[CartIssue], str]:
    """把静默替换、问句加购这类动作挑出来丢掉，返回过滤后的动作、说明和一句追问。

    只动加购和加套餐。改数量、改规格、删单都在已有的行上做，
    顾客看得见，替换不了；拦它们只会把正常的改单弄坏。见 docs/10 第 23、24 节。
    """
    mentions = _mentions(message)
    absent = _absent(reply) and _orders(message) and not _vague(message)
    asking = _asking(message)
    if not mentions and not absent and not asking:
        return actions, [], ""

    # 顾客自造的商品名先抠掉再判「点没点过」，否则榴莲千层里的千层
    # 会命中草莓千层的别名，把这次替换当成顾客自己点的。
    scrubbed = message
    for mention in mentions:
        scrubbed = scrubbed.replace(mention, "□" * len(mention))

    kept: list[dict] = []
    issues: list[CartIssue] = []
    ask = ""
    for index, action in enumerate(actions):
        kind = action.get("type")
        if kind not in ("add_item", "add_combo"):
            kept.append(action)
            continue
        if asking:
            # type 记 ask，前端按这个跳过提示条：顾客只是问了句，不该看到被拒的提示。
            issues.append(CartIssue(index=index, type="ask", message="这句是在问，不是点单，没动购物车"))
            continue
        if _named(action, scrubbed):
            kept.append(action)
            continue
        if mentions:
            reason = f"原话里没有点这一样，顾客要的是{'、'.join(mentions)}，菜单里没有"
            ask = ask or _ask(mentions[0])
        else:
            reason = "回复里已经说没有这一款，这里不能替顾客换一样加进去"
            ask = ask or f"这一款现在点不了，要换成{_label(action)}吗？"
        issues.append(CartIssue(index=index, type=kind, message=reason))
    return kept, issues, ask
