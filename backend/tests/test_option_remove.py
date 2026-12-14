"""规格与装饰的「去掉」测试。

加料之外还有两类：蛋糕的装饰也是多选组，顾客会说 蜡烛不要了；
尺寸、温度、甜度是单选组，顾客会说 不要大杯了。单选组不能空着，
所以只能落成同组默认值，落不成就问一句，不能当成已经办了。
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.ai import addon, fallback
from app.ai.llm import LLMReply
from app.main import app
from app.schemas import CartLine, Focus
from app.services import cart as cart_service

client = TestClient(app)

CAKE = CartLine(
    key="w01|-|deco:生日牌+蜡烛|sweet:标准", item_id="w01", name="六寸草莓奶油蛋糕", unit="个",
    qty=1, unit_price=168, line_total=168, spec={"deco": ["生日牌", "蜡烛"], "sweet": ["标准"]},
)
COFFEE = CartLine(
    key="d01|-|size:大杯|temp:冰", item_id="d01", name="冰美式", unit="杯",
    qty=1, unit_price=22, line_total=22, spec={"size": ["大杯"], "temp": ["冰"]},
)
COFFEE_M = CartLine(
    key="d01|-|size:中杯|temp:冰", item_id="d01", name="冰美式", unit="杯",
    qty=1, unit_price=18, line_total=18, spec={"size": ["中杯"], "temp": ["冰"]},
)
CAKE_M = CartLine(
    key="w01|-|deco:蜡烛|sweet:标准", item_id="w01", name="六寸草莓奶油蛋糕", unit="个",
    qty=1, unit_price=168, line_total=168, spec={"deco": ["蜡烛"], "sweet": ["标准"]},
)


def fake_reply(content="", tool_calls=None):
    return LLMReply(
        content=content,
        tool_calls=tool_calls or [],
        usage={"total_tokens": 100},
        model="deepseek-chat",
    )


def set_spec(spec, key=None, item_id=None):
    body = {"spec": spec}
    if key:
        body["key"] = key
    if item_id:
        body["item_id"] = item_id
    return {"function": {"name": "set_spec", "arguments": json.dumps(body, ensure_ascii=False)}}


def call(message, cart, history=None):
    return client.post(
        "/api/chat", json={"message": message, "cart": cart, "history": history or []}
    )


# ---------- 规则引擎：单选组的去掉 ----------


@pytest.mark.parametrize(
    "message",
    ["不要大杯了", "大杯不要了", "去掉大杯", "不用大杯了"],
)
def test_fallback_drops_single_to_default(message) -> None:
    actions, _ = fallback.parse(message, [COFFEE], Focus(item_id="d01", key=COFFEE.key, qty=1))
    assert actions == [{"type": "set_spec", "key": COFFEE.key, "spec": {"size": ["中杯"]}}]


def test_fallback_asks_when_removing_default() -> None:
    """冰本来就是默认值，没有默认可回，只能问一句换哪个。"""
    actions, reply = fallback.parse("不要冰的", [COFFEE], Focus(item_id="d01", key=COFFEE.key, qty=1))
    assert actions == []
    assert reply.endswith("？") and "冰" in reply


def test_fallback_leaves_unchanged_option_alone() -> None:
    """已经就是中杯，说不要大杯等于什么都没说，不能凭空改一笔。"""
    actions, _ = fallback.parse("不要大杯了", [COFFEE_M], Focus(item_id="d01", key=COFFEE_M.key, qty=1))
    assert actions == []


# ---------- 执行端：装饰也是多选组 ----------


def test_remove_deco_on_cake() -> None:
    from app.schemas import CartAction, CartLineIn, CartRequest

    rows = [CartLineIn(item_id="w01", qty=1, spec={"deco": ["生日牌", "蜡烛"], "sweet": ["标准"]})]
    key = cart_service.execute(CartRequest(cart=rows, actions=[])).cart[0].key
    result = cart_service.execute(
        CartRequest(cart=rows, actions=[CartAction(type="remove_addon", key=key, addons=["蜡烛"])])
    )
    assert result.cart[0].spec["deco"] == ["生日牌"]
    assert result.rejected == []


def test_remove_option_not_offered_says_what_is() -> None:
    from app.schemas import CartAction, CartLineIn, CartRequest

    rows = [CartLineIn(item_id="w01", qty=1, spec={"deco": ["蜡烛"], "sweet": ["标准"]})]
    key = cart_service.execute(CartRequest(cart=rows, actions=[])).cart[0].key
    result = cart_service.execute(
        CartRequest(cart=rows, actions=[CartAction(type="remove_addon", key=key, addons=["奶油"])])
    )
    assert "生日牌" in result.rejected[0].message


# ---------- 动词纠正：模型拿并集动作说去掉 ----------


def test_reword_union_to_remove() -> None:
    actions = [{"type": "set_spec", "key": CAKE.key, "spec": {"deco": ["生日牌"]}}]
    out, reply, note = addon.reword(actions, "蜡烛不要了", [CAKE], Focus(item_id="w01", key=CAKE.key, qty=1))
    assert out == [{"type": "remove_addon", "key": CAKE.key, "addons": ["蜡烛"]}]
    assert reply == "六寸草莓奶油蛋糕去掉了蜡烛"
    assert note


def test_reword_keeps_genuine_add() -> None:
    """再加一个生日牌 是加项，并集本来就对，不能翻成减。"""
    actions = [{"type": "set_spec", "key": CAKE_M.key, "spec": {"deco": ["生日牌"]}}]
    out, reply, note = addon.reword(actions, "再加一个生日牌", [CAKE_M], Focus(item_id="w01", key=CAKE_M.key, qty=1))
    assert out == actions and reply == "" and note == ""


def test_reword_leaves_single_group_alone() -> None:
    actions = [{"type": "set_spec", "key": COFFEE.key, "spec": {"size": ["中杯"]}}]
    out, reply, _note = addon.reword(actions, "不要大杯了", [COFFEE], Focus(item_id="d01", key=COFFEE.key, qty=1))
    assert out == actions and reply == ""


def test_reword_keeps_other_keys() -> None:
    """同时说了两件事时，只把多选那半截翻成减，单选那半截照旧。"""
    actions = [{"type": "set_spec", "key": CAKE.key, "spec": {"deco": ["生日牌"], "sweet": ["少糖"]}}]
    out, _, _ = addon.reword(actions, "蜡烛不要了，甜度改成少糖", [CAKE], Focus(item_id="w01", key=CAKE.key, qty=1))
    assert out[0]["type"] == "set_spec" and out[0]["spec"] == {"sweet": ["少糖"]}
    assert out[1]["type"] == "remove_addon" and out[1]["addons"] == ["蜡烛"]


# ---------- 走完整一轮 ----------


def test_cake_candle_removed_end_to_end(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("六寸草莓奶油蛋糕改成生日牌了。", [set_spec({"deco": ["生日牌"]})]),
    )
    data = call("蜡烛不要了", [{"item_id": "w01", "qty": 1, "spec": {"deco": ["生日牌", "蜡烛"], "sweet": ["标准"]}}]).json()["data"]
    assert data["cart"][0]["spec"]["deco"] == ["生日牌"]
    assert "蜡烛" in data["reply"]


def test_no_tool_call_does_not_leave_a_lie(monkeypatch) -> None:
    """模型只说了「改成中杯了」却没给动作，规则引擎接手；不能说改好了车却没动。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("冰美式改成中杯了，还是冰的。", []),
    )
    data = call("不要大杯了", [{"item_id": "d01", "qty": 1, "spec": {"size": ["大杯"], "temp": ["冰"]}}]).json()["data"]
    assert data["cart"][0]["spec"]["size"] == ["中杯"]
    assert data["totals"]["total"] == 18
