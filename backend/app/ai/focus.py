"""纯指代句的加购落在哪一行。

L2-03 反复红：车里有提拉米苏和冰美式，顾客说 再来一个，模型有时复制提拉米苏、
有时复制冰美式，同一版代码一半概率错。提示词第 38 行已经写了 焦点还在购物车里
就直接按它办，模型照样会挑车里的第一行，这条压不住。

判据不来自原话本身，而来自上下文：原话里没有任何商品名、分类名、套餐名，
也没有规格口味，只有 再来一个、一样的、跟刚才一样 这类指代，那指的就只能是焦点那一行。
这和 grounding 是同一类错的两个方向：那里核 顾客点的是不是这一样，
这里核 顾客没说点哪样时，服务端替他选的那一样对不对。

规则只有一条：纯指代句的加购，商品和规格都以焦点行为准，数量按话里说的。
回复也一起换成服务端按焦点生成的那句，否则会变成 嘴上说提拉米苏、车里加冰美式。
"""

from functools import lru_cache

from app.ai import fallback, grounding
from app.services import menu as menu_service

# 指代词表。用 fallback 那张，但去掉光杆的「再来」：
# 「再来点小吃」「再来一个甜品」里也有这两个字，那是在说品类，不是复制焦点。
REFERENCES = tuple(word for word in fallback.ANAPHORA_ADD if word != "再来")


@lru_cache(maxsize=1)
def _category_words() -> frozenset[str]:
    """分类泛称。话里带了品类，就说明顾客在挑新的，不是在复制焦点。

    菜单分类名之外还要收 grounding 那张泛称表：甜品、甜点、喝的 这些顾客常说，
    但 menu.categories 里写的是更细的名目。
    """
    return frozenset(
        {category.name for category in menu_service.get_menu().categories}
        | set(grounding.CATEGORY_WORDS)
    )


@lru_cache(maxsize=1)
def _spec_words() -> frozenset[str]:
    """规格选项词。再来一个少糖 这种还要改口味，交给模型和 set_spec，别在这里对齐。"""
    words: set[str] = set()
    for item in menu_service.get_items():
        for group in item.specs:
            for option in group.options:
                words.add(option.label)
    return frozenset(words)


def _pure(message: str) -> bool:
    """原话里没点任何具体的东西，只有指代词。"""
    if fallback._match_items(message):
        return False
    # 点名了套餐就不算纯指代：「双人下午茶再来一份」是点这个套餐，
    # 不能拿上一轮的焦点顶替，否则会加错另一套。
    if fallback._match_combo(message) is not None:
        return False
    if any(category in message for category in _category_words()):
        return False
    if any(word in message for word in _spec_words()):
        return False
    return any(word in message for word in REFERENCES)


def align(actions: list[dict], message: str, lines, focus) -> tuple[list[dict], str | None, str]:
    """把纯指代句的加购对齐到焦点行。

    返回 动作、要替换的回复、改了什么。不触发时回复给 None，调用方不动话术。
    只在整轮恰好一条 add_item 时动手：多条加购、加套餐、改单都不属于复制焦点。
    """
    if not _pure(message) or focus is None:
        return actions, None, ""
    if sum(row.get("type") == "add_item" for row in actions) != 1:
        return actions, None, ""

    handled = fallback._anaphora(message, lines, focus)
    if handled is None:
        return actions, None, ""
    aligned, reply = handled
    if not aligned or aligned == actions:
        return actions, None, ""

    before = next(row for row in actions if row.get("type") == "add_item").get("item_id")
    after = aligned[0].get("item_id") or aligned[0].get("combo_id")
    return aligned, reply, f"{before}→{after}"
