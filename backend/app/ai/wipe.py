"""整车清空的原话对照。

一句话配一桌，模型有两条路：调 plan_meal 交给配餐器，或者自己一个接一个 add_item
再补一条 clear_cart。前一条路上配餐器本来就会拦，后一条绕过配餐器直进购物车服务，
车里原有的东西就被冲掉了，顾客只会看到「按 3 人配了……」再加一个总价变了的车。

这一层只守一件事：整车清空必须有原话依据。顾客没说要重新配，就不许清。
"""

from app.ai import fallback
from app.schemas import CartIssue

# 明确表示「这一桌重来」的说法。清空、都删、重新来那一套在规则引擎的表里，
# 这里只补它没有的配餐口语。
REPLACE = ("重新配", "重配", "重新点", "重新来一桌", "换一桌", "重新搭", "重新选")


def authorized(message: str) -> bool:
    """顾客自己说过要清空或者重新配。两条都算，其余的都不算。"""
    return fallback.wants_clear(message) or any(word in message for word in REPLACE)


def ask(lines) -> str:
    """问一句留不留。和配餐器那条分支用同一句，顾客听到的措辞得一致。"""
    names = "、".join(line.name for line in lines[:3])
    if len(lines) > 3:
        names += " 等几样"
    return f"车里现在有{names}，是重新配一桌，还是留着一起算？"


def guard(actions: list[dict], message: str, lines) -> tuple[list[dict], str, CartIssue | None, str]:
    """拦掉没有原话依据的整车清空。

    返回 动作、要问的一句、记录、原因。没拦就原样返回，后三项是空的。

    拦的时候整批丢掉，不是只丢 clear_cart。这一批动作是按空车算的：
    预算、人数、搭配都只对清空后的车成立，留下加购就会出现「原来的提拉米苏
    加上新配的一桌」，既超了顾客说的预算，也和他问的那句对不上。
    """
    if not lines or not actions:
        return actions, "", None, ""
    if not any(row.get("type") == "clear_cart" for row in actions):
        return actions, "", None, ""
    if authorized(message):
        return actions, "", None, ""

    note = "原话没有要求清空或者重新配，这一批动作整批不执行"
    issue = CartIssue(index=0, type="ask", message=note)
    return [], ask(lines), issue, note
