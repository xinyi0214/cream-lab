"""整车清空的原话对照测试。

模型绕过配餐器、自己 add_item 再补一条 clear_cart 时，顾客刚加的那份会被冲掉。
L3-09 那次实跑就是这样：车里有一份提拉米苏，顾客说「三个人一百块以内」，
模型直接清空重配，回复里连问都没问。
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.ai import wipe
from app.ai.llm import LLMReply
from app.main import app
from app.schemas import CartLine

client = TestClient(app)

CART = [{"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}}]
NAMES = [
    CartLine(
        key="c01|addon:|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=1,
        unit_price=32, line_total=32, spec={"sweet": ["标准"], "addon": []},
    )
]


def fake_reply(content="", tool_calls=None):
    return LLMReply(
        content=content,
        tool_calls=tool_calls or [],
        usage={"total_tokens": 100},
        model="deepseek-chat",
    )


def add(item_id, qty=1):
    return {"function": {"name": "add_item", "arguments": json.dumps({"item_id": item_id, "qty": qty})}}


def clear():
    return {"function": {"name": "clear_cart", "arguments": "{}"}}


def plan(replace):
    body = {"people": 3, "budget": 100, "replace_existing": replace}
    return {"function": {"name": "plan_meal", "arguments": json.dumps(body)}}


def call(message, cart=None, history=None):
    return client.post(
        "/api/chat", json={"message": message, "cart": cart or [], "history": history or []}
    )


# ---------- 哪些话算顾客自己要清空 ----------


@pytest.mark.parametrize(
    "message",
    ["都删了", "清空吧", "全都不要了", "重新配一桌", "把这桌重配一下", "换一桌吧", "重新点"],
)
def test_authorized_yes(message) -> None:
    assert wipe.authorized(message) is True


@pytest.mark.parametrize(
    "message",
    ["三个人一百块以内", "来点不太甜的", "提拉米苏不要了", "先把提拉米苏删掉", "再加一杯热可可"],
)
def test_authorized_no(message) -> None:
    assert wipe.authorized(message) is False


# ---------- 拦不拦 ----------


def test_guard_blocks_unasked_clear() -> None:
    actions = [{"type": "clear_cart"}, {"type": "add_item", "item_id": "t01", "qty": 1}]
    kept, ask, issue, note = wipe.guard(actions, "三个人一百块以内", NAMES)
    assert kept == []
    assert "重新配一桌" in ask and "提拉米苏" in ask
    assert issue is not None and issue.type == "ask"
    assert note


def test_guard_allows_asked_clear() -> None:
    actions = [{"type": "clear_cart"}]
    kept, ask, issue, note = wipe.guard(actions, "都删了", NAMES)
    assert kept == actions and ask == "" and issue is None and note == ""


def test_guard_ignores_empty_cart() -> None:
    actions = [{"type": "clear_cart"}, {"type": "add_item", "item_id": "t01", "qty": 1}]
    kept, ask, issue, _ = wipe.guard(actions, "三个人一百块以内", [])
    assert kept == actions and ask == "" and issue is None


def test_guard_ignores_batches_without_clear() -> None:
    actions = [{"type": "add_item", "item_id": "c01", "qty": 1}]
    kept, ask, issue, _ = wipe.guard(actions, "再来一个提拉米苏", NAMES)
    assert kept == actions and ask == "" and issue is None


# ---------- 走完整一轮：模型硬清车 ----------


def test_unasked_clear_keeps_cart(monkeypatch) -> None:
    """模型直接给 clear_cart 加一桌，顾客没说过重新配，整车不许动。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "按 3 人配了一桌，一共 95 元。",
            [clear(), add("t01"), add("b01"), add("d01")],
        ),
    )
    data = call("三个人一百块以内", CART).json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["c01"]
    assert "重新配" in data["reply"] and "留着" in data["reply"]
    assert data["actions"] == []
    assert data["rejected"][0]["type"] == "ask"


def test_asked_clear_goes_through(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("行，清空了重新点。", [clear()]),
    )
    data = call("都删了", CART).json()["data"]
    assert data["cart"] == []
    assert data["reply"] == "行，清空了重新点。"


# ---------- 走完整一轮：模型自己填 replace_existing ----------


def test_plan_replace_without_ask_is_blocked(monkeypatch) -> None:
    """replace_existing 是模型填的，顾客没说过就得照问。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("按 3 人配了一桌，一共 95 元。", [plan(True)]),
    )
    data = call("三个人一百块以内", CART).json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["c01"]
    assert "重新配" in data["reply"]


def test_plan_replace_with_ask_goes_through(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("", [plan(True)]),
    )
    data = call("重新配一桌，三个人一百块以内", CART).json()["data"]
    assert "c01" not in [line["item_id"] for line in data["cart"]]
    assert data["totals"]["total"] <= 100
