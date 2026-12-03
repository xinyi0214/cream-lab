"""工具定义与动作解析。

DeepSeek 有时返回标准 tool_calls，有时把动作写成正文里的 JSON，两种都得接，
只接一种在生产上必挂。见 ARCHITECTURE.md 风险项与 ADR-0002。
"""

import json
import re

TOOL_NAMES = ("add_item", "set_qty", "remove_item", "clear_cart", "checkout")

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
            "name": "set_qty",
            "description": "把购物车里某一行的数量改成指定值。改成 0 等同于删除。",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "购物车行的指纹，最精确"},
                    "item_id": {"type": "string", "description": "不知道指纹时用商品 id 指代"},
                    "qty": {"type": "integer", "description": "改成的数量"},
                },
                "required": ["qty"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_item",
            "description": "从购物车里删掉一行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "购物车行的指纹，最精确"},
                    "item_id": {"type": "string", "description": "不知道指纹时用商品 id 指代"},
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
]

_FENCE = re.compile(r"```(?:json)?\s*(.+?)```", re.S)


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
