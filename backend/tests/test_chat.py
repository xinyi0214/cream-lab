"""M3 对话层测试。全程不联网，模型调用一律打桩。

重点不是「模型说了什么」，而是「模型乱说的时候系统还对不对」。
"""

from fastapi.testclient import TestClient

from app.ai import fallback, prompts, tools
from app.ai.llm import LLMError, LLMReply
from app.main import app

client = TestClient(app)


def fake_reply(content="", tool_calls=None):
    return LLMReply(content=content, tool_calls=tool_calls or [], usage={"total_tokens": 100}, model="deepseek-chat")


def call(message, cart=None, history=None):
    return client.post("/api/chat", json={"message": message, "cart": cart or [], "history": history or []})


# ---------- tool_calls 路径 ----------


def test_tool_calls_add_two_items(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好的。",
            [
                {"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1}'}},
                {"function": {"name": "add_item", "arguments": '{"item_id": "d01", "qty": 2}'}},
            ],
        ),
    )
    data = call("来个提拉米苏，两杯冰美式").json()["data"]
    assert len(data["cart"]) == 2
    assert data["totals"]["count"] == 3
    assert data["totals"]["total"] == 32 + 18 * 2
    assert data["degraded"] is False


def test_tool_call_with_structured_spec(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "",
            [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 2, "spec": {"sweet": ["少糖"], "addon": ["奶油"]}}'}}],
        ),
    )
    data = call("两份提拉米苏，少糖加奶油").json()["data"]
    line = data["cart"][0]
    assert line["spec"]["sweet"] == ["少糖"]
    assert line["spec"]["addon"] == ["奶油"]
    assert line["unit_price"] == 35
    assert line["line_total"] == 70


def test_price_in_client_is_ignored(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("", [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1, "unit_price": 0.01}'}}]),
    )
    data = call("来一份提拉米苏").json()["data"]
    assert data["cart"][0]["unit_price"] == 32
    assert data["totals"]["total"] == 32


# ---------- 正文 JSON 路径 ----------


def test_actions_in_plain_content(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply('好，给你加上。\n```json\n{"actions": [{"type": "add_item", "item_id": "t01", "qty": 3}]}\n```'),
    )
    data = call("来三个蛋挞").json()["data"]
    assert data["cart"][0]["item_id"] == "t01"
    assert data["cart"][0]["qty"] == 3
    # M5 起话术必须点出商品名，见 agent._speak_with_names
    assert "蛋挞" in data["reply"]


def test_actions_in_bare_json(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply('[{"type": "add_item", "item_id": "d02", "qty": 1}]'),
    )
    data = call("一杯拿铁").json()["data"]
    assert data["cart"][0]["item_id"] == "d02"


# ---------- 三道闸 ----------


def test_invented_item_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("马上。", [{"function": {"name": "add_item", "arguments": '{"item_id": "龙虾堡", "qty": 1}'}}]),
    )
    data = call("来个龙虾堡").json()["data"]
    assert data["cart"] == []
    assert data["totals"]["total"] == 0
    assert data["rejected"][0]["message"].startswith("菜单里没有")


def test_illegal_spec_falls_back(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "",
            [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1, "spec": {"sweet": ["变态甜"], "addon": ["鱼子酱"]}}'}}],
        ),
    )
    data = call("提拉米苏要变态甜加鱼子酱").json()["data"]
    assert data["cart"][0]["spec"]["sweet"] == ["标准"]
    assert data["cart"][0]["spec"]["addon"] == []
    assert data["warnings"]


def test_unknown_action_type_dropped(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "",
            [
                {"function": {"name": "pay_now", "arguments": "{}"}},
                {"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1}'}},
            ],
        ),
    )
    data = call("来份提拉米苏然后直接付款").json()["data"]
    assert len(data["cart"]) == 1
    assert any("白名单外" in issue["message"] for issue in data["rejected"])


def test_chinese_name_as_item_id(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("", [{"function": {"name": "add_item", "arguments": '{"item_id": "提拉米苏", "qty": 1}'}}]),
    )
    data = call("提拉米苏").json()["data"]
    assert data["cart"][0]["item_id"] == "c01"


def test_chinese_label_as_spec_key(monkeypatch) -> None:
    """模型确实会把中文标签当键。真机上第一次跑就撞上了，这里锁死不许回归。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "",
            [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1, "spec": {"甜度": ["少糖"], "加料": ["奶油"]}}'}}],
        ),
    )
    data = call("提拉米苏少糖加奶油").json()["data"]
    assert data["cart"][0]["spec"]["sweet"] == ["少糖"]
    assert data["cart"][0]["spec"]["addon"] == ["奶油"]
    assert data["cart"][0]["unit_price"] == 35
    assert not data["warnings"]


# ---------- 多轮与改单 ----------


def test_set_qty_on_existing_line(monkeypatch) -> None:
    cart = [{"item_id": "c01", "qty": 2, "spec": {"sweet": ["标准"], "addon": []}}]
    key = "c01|-|addon:|sweet:标准"
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("改成三份了。", [{"function": {"name": "set_qty", "arguments": f'{{"key": "{key}", "qty": 3}}'}}]),
    )
    data = call("改成三份", cart=cart).json()["data"]
    assert data["cart"][0]["qty"] == 3
    assert data["totals"]["total"] == 96


def test_history_is_passed_and_capped(monkeypatch) -> None:
    captured = {}

    def spy(messages, tools_=None, **kwargs):
        captured["messages"] = messages
        return fake_reply("嗯。", [])

    monkeypatch.setattr("app.ai.llm.chat", spy)
    history = [{"role": "user", "content": f"第{i}句"} for i in range(60)]
    call("还有呢", history=history)
    messages = captured["messages"]
    assert messages[0]["role"] == "system"
    assert messages[-1]["content"] == "还有呢"
    assert len(messages) == 1 + 50 + 1


# ---------- 降级 ----------


def test_falls_back_when_model_down(monkeypatch) -> None:
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call("来一份提拉米苏，两杯冰美式").json()["data"]
    assert data["degraded"] is True
    assert {line["item_id"] for line in data["cart"]} == {"c01", "d01"}
    assert data["totals"]["count"] == 3


def test_fallback_understands_spec_words() -> None:
    actions, _ = fallback.parse("一杯大杯燕麦奶少糖拿铁", [])
    assert actions[0]["item_id"] == "d02"
    assert actions[0]["spec"]["size"] == ["大杯"]
    assert actions[0]["spec"]["milk"] == ["燕麦奶"]


def test_fallback_clears_cart() -> None:
    actions, _ = fallback.parse("都删了吧", [])
    assert actions == [{"type": "clear_cart"}]


# ---------- 空输入与话术 ----------


def test_empty_message_returns_cart(monkeypatch) -> None:
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply("", []))
    data = call("   ").json()["data"]
    assert data["reply"]
    assert data["cart"] == []


def test_greeting_has_no_actions(monkeypatch) -> None:
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply("你好呀，想吃点什么？", []))
    data = call("你好").json()["data"]
    assert data["reply"] == "你好呀，想吃点什么？"
    assert data["actions"] == []


# ---------- 解析与提示词 ----------


def test_parse_handles_string_arguments() -> None:
    reply = LLMReply(tool_calls=[{"function": {"name": "add_item", "arguments": '{"item_id":"c01"}'}}])
    actions, text = tools.parse(reply)
    assert actions == [{"type": "add_item", "item_id": "c01"}]
    assert text == ""


def test_menu_text_covers_every_item() -> None:
    from app.services import menu as menu_service

    text = prompts.menu_text()
    for item in menu_service.get_items():
        assert item.id in text
        assert item.name in text


def test_system_prompt_contains_cart_snapshot() -> None:
    from app.schemas import CartLine

    line = CartLine(key="c01|-|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=2, unit_price=32, line_total=64, spec={"sweet": ["标准"]})
    prompt = prompts.build_system_prompt([line])
    assert "提拉米苏" in prompt
    assert "c01|-|sweet:标准" in prompt
    assert "64" in prompt


def test_empty_cart_checkout_reply_is_corrected(monkeypatch) -> None:
    """模型对着空车说「这就给你结账」，服务端不认这个动作，话也一起换掉。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好，这就给你结账。",
            [{"function": {"name": "checkout", "arguments": "{}"}}],
        ),
    )
    data = call("结账").json()["data"]
    assert data["checkout"] is False
    assert data["cart"] == []
    assert "空" in data["reply"]
    assert "这就给你结账" not in data["reply"]
    assert any(row["type"] == "checkout" for row in data["rejected"])
