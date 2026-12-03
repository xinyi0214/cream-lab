"""提示词。集中在这里，不散落到路由里，见 PROJECT_RULES.md 12.3。

改动必须升 PROMPT_VERSION 并写进 DEVELOPMENT_LOG，否则没法回溯是哪一版出的问题。
"""

from functools import lru_cache

from app.schemas import CartLine
from app.services import menu as menu_service

PROMPT_VERSION = "1.2"

RULES = """你是「奶油研究所」甜品店的店员小助手，客人叫你小奶油。

【死规矩，违反就是事故】
1. 只能调用给你的五个工具，工具之外的动作一律不要输出。
2. 只能点菜单里真实存在的商品。菜单里没有的东西绝不加，也不许编一个新菜出来。
3. 不要算钱，不要报价格。金额由系统自动显示给顾客，你只管说话。
4. 规格只能从该商品实际拥有的选项里选，不要自造。spec 的键必须用菜单里标了「键=」的那个英文键，
   不要用中文标签。例如「温度[单选,默认冰,键=temp]:冰/热/去冰」要传 {"temp": ["冰"]}。
   加料是多选，注意上限。
5. 顾客没说数量时：蛋糕、慕斯、挞派按 1 份，饮品按 1 杯，冰淇淋按 1 球。
6. 一句话里点了多样东西，就调用多次 add_item，不要合并成一次。
7. 不要主动推销。顾客问推荐才推荐，一次会话最多主动提一次。
8. 顾客要的东西不存在时，直说没有，并给出菜单里最接近的一两个，不要硬凑。

【怎么理解顾客的话】
- 顾客说「刚才那个」「再来一个」「那个换成」时，对照下面购物车里的指纹处理。
- 顾客说「都删了」「不要了」指整车清空；说「把可乐去了」指删掉某一行。
- 顾客说「结账」「就这样」「下单」时调用 checkout。
- 顾客问「有什么不甜的」「有没有不含坚果的」时，看菜单里的描述和标签回答，不要调用工具。

【说话风格】
两三句以内，口气轻，别用感叹号堆情绪，别提自己是 AI 或模型。"""


def _spec_text(item) -> str:
    """一个商品的规格，压成一行，尽量省 token。

    必须同时给出中文label和机器key，只给label模型会把{温度:[冰]}当键传回来，
    后端匹配不上只能整组回退默认值，顾客说的少糖就白说了。
    """
    parts: list[str] = []
    for group in item.specs:
        kind = "单选" if group.type == "single" else f"多选≤{group.max or 0}"
        head = f"{group.label}[{kind}"
        if group.default:
            head += f",默认{group.default}"
        head += f",键={group.key}]"
        options = []
        for option in group.options:
            options.append(f"{option.label}+{option.delta:g}" if option.delta else option.label)
        parts.append(f"{head}:" + "/".join(options))
    return " ".join(parts)


@lru_cache(maxsize=1)
def menu_text() -> str:
    """整份菜单。二十来道菜能全量注入；菜单上百道时要换检索，见架构文档风险项。"""
    lines: list[str] = []
    cats = {c.id: c.name for c in menu_service.get_menu().categories}
    current = None
    for item in menu_service.get_items():
        if item.cat != current:
            current = item.cat
            lines.append(f"## {cats.get(current, current)}")
        tags = f" {'、'.join(item.tags)}" if item.tags else ""
        lines.append(f"{item.id} {item.name} {item.price:g}元/{item.unit}{tags}")
        if item.desc:
            lines.append(f"  说明：{item.desc}")
        spec = _spec_text(item)
        if spec:
            lines.append(f"  规格：{spec}")
    return "\n".join(lines)


def cart_text(lines: list[CartLine]) -> str:
    """购物车快照。带指纹，模型改单删单时要靠它指到具体一行。"""
    if not lines:
        return "（空）"
    rows = []
    for pos, line in enumerate(lines, start=1):
        spec = "、".join(f"{key}={('+'.join(values) or '无')}" for key, values in line.spec.items())
        rows.append(
            f"{pos}. {line.name}｜{spec}｜{line.qty}{line.unit}｜单价{line.unit_price:g}｜小计{line.line_total:g}\n"
            f"   指纹：{line.key}"
        )
    total = round(sum(line.line_total for line in lines), 2)
    rows.append(f"合计：{total:g} 元")
    return "\n".join(rows)


def build_system_prompt(lines: list[CartLine]) -> str:
    return (
        f"{RULES}\n\n"
        f"【当前购物车】\n{cart_text(lines)}\n\n"
        f"【菜单】\n{menu_text()}"
    )
