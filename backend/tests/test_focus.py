"""指代对齐测试。L2-03 的错因不在词表，在上下文：顾客没说点哪样，模型替他选错了一行。

规则只有一条：纯指代句的加购，商品和规格都以焦点行为准，数量按话里说的。
光指代不够，话里还得没有商品名、没有品类、没有规格口味，否则那是在挑新的。
"""

import pytest
from fastapi.testclient import TestClient

from app.ai import focus
from app.ai.llm import LLMReply
from app.main import app
from app.schemas import CartLine, Focus

client = TestClient(app)

C01 = CartLine(
    key="c01|addon:|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=1,
    unit_price=32, line_total=32, spec={"sweet": ["标准"], "addon": []},
)
D01 = CartLine(
    key="d01|addon:|size:中杯|temp:冰", item_id="d01", name="冰美式", unit="杯", qty=1,
    unit_price=22, line_total=22, spec={"temp": ["冰"], "size": ["中杯"], "addon": []},
)


def fake_reply(content="", tool_calls=None):
    return LLMReply(content=content, tool_calls=tool_calls or [], usage={"total_tokens": 100}, model="deepseek-chat")


def add(item_id, qty=1, spec=None):
    body = f'{{"item_id": "{item_id}", "qty": {qty}'
    if spec:
        body += f', "spec": {spec}'
    return {"function": {"name": "add_item", "arguments": body + "}"}}


@pytest.mark.parametrize(
    "message",
    ["再来一个", "再来一份", "一样的", "同样的", "跟刚才一样", "再要一个"],
)
def test_pure_reference(message) -> None:
    assert focus._pure(message) is True


@pytest.mark.parametrize(
    "message",
    [
        "再来一杯冰美式",
        "再来一个提拉米苏",
        "再来一个甜品",
        "再来点小吃",
        "再来一个下午茶",
        "再来一个，少糖",
        "再要一个冰的",
    ],
)
def test_not_pure_reference(message) -> None:
    """点了名字、说了品类、带了口味，都不算纯指代，不在这里替他定。"""
    assert focus._pure(message) is False


def test_wrong_item_is_aligned_to_focus() -> None:
    actions = [{"type": "add_item", "item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}}]
    out, reply, moved = focus.align(actions, "再来一个", [C01, D01], Focus(item_id="d01", key=D01.key, qty=1))
    assert [row["item_id"] for row in out] == ["d01"]
    assert moved == "c01→d01"
    assert "冰美式" in reply, "话术也得换，否则嘴上说提拉米苏、车里加冰美式"


def test_spec_follows_focus() -> None:
    """焦点是少糖的提拉米苏，复制出来的那份也必须少糖。"""
    sweet = C01.model_copy(update={"spec": {"sweet": ["少糖"], "addon": []}, "key": "c01|addon:|sweet:少糖"})
    actions = [{"type": "add_item", "item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}}]
    out, _, moved = focus.align(actions, "再来一个", [sweet], Focus(item_id="c01", key=sweet.key, qty=1))
    assert out[0]["spec"] == {"sweet": ["少糖"], "addon": []}
    assert moved


def test_already_right_is_untouched() -> None:
    actions = [{"type": "add_item", "item_id": "d01", "qty": 1, "spec": {"temp": ["冰"], "size": ["中杯"], "addon": []}}]
    out, reply, moved = focus.align(actions, "再来一个", [C01, D01], Focus(item_id="d01", key=D01.key, qty=1))
    assert out == actions
    assert reply is None and moved == ""


def test_no_focus_leaves_it_alone() -> None:
    actions = [{"type": "add_item", "item_id": "c01", "qty": 1}]
    out, reply, moved = focus.align(actions, "再来一个", [C01, D01], None)
    assert out == actions and reply is None and moved == ""


def test_focus_row_gone_leaves_it_alone() -> None:
    """焦点指的那行被删了，车里还有别的行，不猜，交给模型和规则引擎。"""
    ghost = Focus(item_id="d01", key="d01|addon:|size:大杯|temp:冰", qty=1)
    other = C01.model_copy(update={"key": "c01|addon:|sweet:多糖", "spec": {"sweet": ["多糖"], "addon": []}})
    actions = [{"type": "add_item", "item_id": "b01", "qty": 1}]
    out, reply, moved = focus.align(actions, "再来一个", [C01, other], ghost)
    assert out == actions and reply is None and moved == ""


def test_multiple_adds_are_untouched() -> None:
    actions = [
        {"type": "add_item", "item_id": "c01", "qty": 1},
        {"type": "add_item", "item_id": "d01", "qty": 1},
    ]
    out, reply, _moved = focus.align(actions, "再来一个", [C01, D01], Focus(item_id="d01", key=D01.key, qty=1))
    assert out == actions and reply is None


def test_single_line_cart_is_the_target() -> None:
    """焦点丢了但车里只有一行，那一行就是目标，和规则引擎同一套优先级。"""
    actions = [{"type": "add_item", "item_id": "c01", "qty": 1}]
    out, _, moved = focus.align(actions, "再来一个", [C01], None)
    assert [row["item_id"] for row in out] == ["c01"]
    assert moved == ""


def test_http_wrong_row_is_corrected(monkeypatch) -> None:
    """端到端：车里两行，焦点在冰美式，模型给提拉米苏，最后加的是冰美式。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("提拉米苏再加1份。", [add("c01")]),
    )
    cart = [
        {"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}},
        {"item_id": "d01", "qty": 1, "spec": {"temp": ["冰"], "size": ["中杯"], "addon": []}},
    ]
    data = client.post(
        "/api/chat",
        json={"message": "再来一个", "cart": cart, "history": [], "focus": {"item_id": "d01", "qty": 1}},
    ).json()["data"]
    assert [(line["item_id"], line["qty"]) for line in data["cart"]] == [("c01", 1), ("d01", 2)]
    assert "冰美式" in data["reply"]
    assert "提拉米苏再加" not in data["reply"]
