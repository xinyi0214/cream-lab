"""工具定义与动作解析。

DeepSeek 有时返回标准 tool_calls，有时把动作写成正文里的 JSON，两种都得接，
只接一种在生产上必挂。见 ARCHITECTURE.md 风险项与 ADR-0002。
"""

import json
import re

TOOL_NAMES = (
    "add_item", "set_qty", "set_spec", "remove_addon", "remove_item",
    "clear_cart", "checkout", "add_combo",
)

# L3 单独一个工具，不混进购物车动作里。
# 它只传条件与可选的方案，最后由配餐器和校验层决定落什么，见 ADR-0011。
PLAN_TOOL = "plan_meal"

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "add_item",
            "description": "把商品加入购物车。一个商品调一次。",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {"type": "string", "description": "菜单里的商品 id，例如 c01"},
                    "qty": {"type": "integer", "description": "数量，正整数"},
                    "spec": {
                        "type": "object",
                        "description": (
                            "规格，键为规格名，值为选中的选项数组。"
                            "例如 {\"sweet\": [\"少糖\"], \"addon\": [\"奶油\"]}。不指定就不传。"
                        ),
                        "additionalProperties": {"type": "array", "items": {"type": "string"}},
                    },
                },
                "required": ["item_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_combo",
            "description": (
                "把整个套餐加进购物车。顾客说了套餐名，或者说「来个双人下午茶」「儿童套餐」时用。"
                "套餐里包含哪几样由系统展开，不要自己拆成几次 add_item，"
                "拆了就认不出是套餐，优惠会没掉。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "combo_id": {"type": "string", "description": "菜单里的套餐 id，例如 cb1"},
                },
                "required": ["combo_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_qty",
            "description": (
                "把购物车里某一行的数量改成指定值。改成 0 等同于删除。"
                "改整个套餐的份数时传 combo_id 和 qty（qty 是套数，例如两套传 2），"
                "不要只改展开后的第一行，也不要逐行改。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "购物车行的指纹，最精确"},
                    "item_id": {"type": "string", "description": "不知道指纹时用商品 id 指代"},
                    "combo_id": {"type": "string", "description": "要改整套份数时传套餐 id，例如 cb1"},
                    "qty": {"type": "integer", "description": "改成的数量；传 combo_id 时是套餐套数"},
                },
                "required": ["qty"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_spec",
            "description": (
                "改购物车里某一行的规格，比如「换成冰的」「改大杯」「换燕麦奶」「加点可可粉」。"
                "spec 里只填要改的那几项，没提到的规格保持原值；"
                "加料是多选，会自动叠加，不用把已有的重复写进来。只改规格不改数量。"
                "改套餐里的某一行时传 combo_id 加那一行的 item_id 或 key，只动套餐里的那一行；"
                "不要用 combo_id 对整套里每一样统一改规格，规格是每样商品自己的。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "购物车行的指纹，最精确"},
                    "item_id": {"type": "string", "description": "不知道指纹时用商品 id 指代"},
                    "combo_id": {
                        "type": "string",
                        "description": "要改的是套餐里的某一行时传套餐 id，例如 cb1，只用来定位那一行",
                    },
                    "spec": {
                        "type": "object",
                        "description": (
                            "要改的规格，键用菜单里的键名，值为选中的选项数组。"
                            "例如 {\"temp\": [\"冰\"]} 或 {\"addon\": [\"可可粉\"]}。"
                        ),
                        "additionalProperties": {"type": "array", "items": {"type": "string"}},
                    },
                },
                "required": ["spec"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_addon",
            "description": (
                "把某一行的加料去掉，比如「不要可可粉了」「提拉米苏不加坚果碎」。"
                "只减加料，不减数量也不删整行：「不要可可粉」不等于「提拉米苏不要了」。"
                "addons 填要减掉的加料名，必须和菜单里写的一字不差。"
                "要减的是套餐里某一行的加料时传 combo_id 加那一行的 item_id 或 key，只动那一行。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "购物车行的指纹，最精确"},
                    "item_id": {"type": "string", "description": "不知道指纹时用商品 id 指代"},
                    "combo_id": {
                        "type": "string",
                        "description": "要减的是套餐里某一行的加料时传套餐 id，例如 cb1，只用来定位那一行",
                    },
                    "addons": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要减掉的加料名，例如 [\"可可粉\"]",
                    },
                },
                "required": ["addons"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_item",
            "description": (
                "从购物车里删掉一行。删整个套餐时传 combo_id，整套展开的行一起删；"
                "只删套餐里的某一样时用那一行的 key 或 item_id，不要传 combo_id。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "购物车行的指纹，最精确"},
                    "item_id": {"type": "string", "description": "不知道指纹时用商品 id 指代"},
                    "combo_id": {"type": "string", "description": "要删整个套餐时传套餐 id，例如 cb1"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clear_cart",
            "description": "清空购物车。顾客说都删了、不要了、重新来的时候用。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "checkout",
            "description": "顾客确认结账时调用。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": PLAN_TOOL,
            "description": (
                "顾客没说要哪一样，只给了人数、预算或口味偏好时调用，例如"
                "「三个人一百块以内」「来点不太甜的」「随便配一桌」。"
                "系统会按这些条件配一桌放进购物车。"
                "顾客点的是具体商品时不要用这个，直接用 add_item。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "people": {"type": "integer", "description": "几个人吃，正整数"},
                    "budget": {
                        "type": "number",
                        "description": "总预算，单位元。顾客没说就不传，不要自己编一个",
                    },
                    "sweetness": {
                        "type": "string",
                        "enum": ["low", "normal", "high", "any"],
                        "description": "甜度偏好。不太甜、不要太甜填 low；不吃太淡填 high；没说填 any",
                    },
                    "avoid_tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "要避开的东西，填过敏原。只能用菜单里标注过的这些："
                            "乳制品、蛋、麸质、坚果、花生、大豆、芒果、酒精、肉桂、咖啡因、芝麻、鱼、甲壳类。"
                            "顾客说坚果过敏、不要含酒精的，就填对应那一个词。没提到就不传"
                        ),
                    },
                    "replace_existing": {
                        "type": "boolean",
                        "description": (
                            "购物车不是空的时候才需要。顾客明确说重新配一桌就传 true；"
                            "顾客还没回答留不留车里东西时不要传"
                        ),
                    },
                    "picks": {
                        "type": "array",
                        "description": (
                            "你自己想好的一桌，可选。不填就交给系统配。"
                            "填了系统会校验人数与预算，不合格会自动换掉"
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "item_id": {"type": "string", "description": "菜单里的商品 id"},
                                "qty": {"type": "integer", "description": "数量"},
                                "spec": {
                                    "type": "object",
                                    "description": "规格，键为英文键，值为选中项数组，不指定就不传",
                                    "additionalProperties": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                    },
                                },
                            },
                            "required": ["item_id"],
                        },
                    },
                },
                "required": ["people"],
            },
        },
    },
]

_FENCE = re.compile(r"```(?:json)?\s*(.+?)```", re.DOTALL)


def _loads(text: str):
    """尽力把一段文本当 JSON 读。失败返回 None，不抛。"""
    if not text:
        return None
    text = text.strip()
    for candidate in (text,):
        try:
            return json.loads(candidate)
        except (ValueError, TypeError):
            pass
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(text[start : end + 1])
        except (ValueError, TypeError):
            return None
    start, end = text.find("["), text.rfind("]")
    if 0 <= start < end:
        try:
            return json.loads(text[start : end + 1])
        except (ValueError, TypeError):
            return None
    return None


def _as_action_list(data) -> list[dict]:
    """把各种可能的形状归一成动作列表。"""
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        for key in ("actions", "action", "tool_calls", "calls"):
            value = data.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
            if isinstance(value, dict):
                return [value]
        if data.get("type") or data.get("name"):
            return [data]
    return []


def parse(reply) -> tuple[list[dict], str]:
    """从模型回复里抽出动作与话术。

    优先 tool_calls，其次正文里的 JSON 块，再其次正文里的裸 JSON。
    正文里剩下的自然语言就是回复文本。
    """
    actions: list[dict] = []
    texts: list[str] = []

    for call in reply.tool_calls or []:
        fn = call.get("function") or {}
        name = fn.get("name")
        args = fn.get("arguments")
        payload = args if isinstance(args, dict) else _loads(args or "")
        if isinstance(payload, dict):
            actions.append({"type": name, **payload})
        elif name:
            actions.append({"type": name})

    content = (reply.content or "").strip()
    if content:
        fenced = _FENCE.search(content)
        parsed = _loads(fenced.group(1)) if fenced else None
        if parsed is None:
            parsed = _loads(content)
        found = _as_action_list(parsed)
        if found:
            actions.extend(found)
            content = (content[: fenced.start()] + content[fenced.end() :]).strip() if fenced else ""
        if content:
            texts.append(content)

    return actions, " ".join(texts).strip()
