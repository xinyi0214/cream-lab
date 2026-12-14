"""L1-12 二次校验测试。模型全打桩，测的是「原话里没点这一样时，系统不许替顾客加」。

这一条是评测里唯一会真花钱的错：顾客点菜单上没有的榴莲千层，模型嘴上说没有、
动作里却加了草莓千层。提示词压不住，靠 grounding 在落地前核一遍。
"""

import pytest
from fastapi.testclient import TestClient

from app.ai import grounding
from app.ai.llm import LLMError, LLMReply
from app.main import app

client = TestClient(app)


def fake_reply(content="", tool_calls=None):
    return LLMReply(content=content, tool_calls=tool_calls or [], usage={"total_tokens": 100}, model="deepseek-chat")


def add(item_id, qty=1, spec=None):
    body = f'{{"item_id": "{item_id}", "qty": {qty}'
    if spec:
        body += f', "spec": {spec}'
    return {"function": {"name": "add_item", "arguments": body + "}"}}


def call(message, cart=None, history=None):
    return client.post("/api/chat", json={"message": message, "cart": cart or [], "history": history or []})


# ---------- 词表：哪些话算点了菜单上没有的东西 ----------


@pytest.mark.parametrize(
    "message,expected",
    [
        ("来一份榴莲千层", ["榴莲千层"]),
        ("来个脏脏包", ["脏脏包"]),
        ("要一份芒果班戟，" + "谢谢", ["芒果班戟"]),
    ],
)
def test_off_menu_mention_found(message, expected) -> None:
    assert grounding._mentions(message) == expected


@pytest.mark.parametrize(
    "message",
    [
        "来一份提拉米苏，少糖",
        "两杯拿铁",
        "来一罐黄油曲奇",
        "随便来一份甜点",
        "不要含酒精的，随便来一份甜点",
        "再来一个",
        "就要你说的第一个",
        "你们几点关门",
        "有纯素的吗，我不吃蛋奶",
        "能开发票吗",
        "两个人，六十块左右，随便配点",
        "太贵了，八十块以内重新配",
        "提拉米苏含酒精吗，我开车来的",
    ],
)
def test_normal_speech_has_no_mention(message) -> None:
    assert grounding._mentions(message) == []


# ---------- 拦截本身 ----------


def test_silent_substitution_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "榴莲千层我们菜单里没有。最接近的是草莓千层，还有芒果慕斯，要不要试试？",
            [add("c02")],
        ),
    )
    data = call("来一份榴莲千层").json()["data"]
    assert data["cart"] == []
    assert data["totals"]["total"] == 0
    assert any("原话里没有点这一样" in issue["message"] for issue in data["rejected"])
    # 模型那句本来就是先说明没有、再问要不要换，可以原样给顾客看
    assert "要不要试试" in data["reply"]


def test_substitution_with_claim_is_reworded(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好，给你加了草莓千层。", [add("c02")]),
    )
    data = call("来一份榴莲千层").json()["data"]
    assert data["cart"] == []
    assert "榴莲千层" in data["reply"]
    assert "加上了" not in data["reply"]


def test_same_sentence_keeps_what_was_ordered(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好。", [add("c02"), add("t01")]),
    )
    data = call("来一份榴莲千层和一个葡式蛋挞").json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["t01"]


def test_named_item_is_not_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好。", [add("c02")]),
    )
    data = call("来一份草莓千层").json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["c02"]


def test_partial_name_is_not_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好。", [add("g01")]),
    )
    data = call("来一罐黄油曲奇").json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["g01"]


def test_vague_request_allows_recommendation(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("菜单里没有特别淡的，草莓千层还算清爽。", [add("c02")]),
    )
    data = call("随便来一份甜点").json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["c02"]


def test_out_of_stock_substitution_blocked(monkeypatch) -> None:
    """点的是菜单里真有的东西，但那款下架了。模型换了一样加进去，同样不许。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("提拉米苏今天已经下架了，给你换草莓千层。", [add("c02")]),
    )
    data = call("来一份提拉米苏").json()["data"]
    assert data["cart"] == []
    assert any("不能替顾客换一样" in issue["message"] for issue in data["rejected"])


def test_knowledge_question_does_not_add(monkeypatch) -> None:
    """顾客只是问有没有纯素的，模型答对了却顺手加一份含黄油的可颂，这份不该进车。

    这条原名叫 question_reply_does_not_trigger_absence，守的是「答句里说菜单里没有，
    别当缺货拦正常动作」。加了问句判据之后，它更早就被拦下了：顾客根本没点，
    加什么都多余。断言改成零行、答句保留、记录 type 为 ask。
    """
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("菜单里没有标注纯素的款，原味可颂用的是黄油。", [add("b01")]),
    )
    data = call("有纯素的吗").json()["data"]
    assert data["cart"] == []
    assert "黄油" in data["reply"]
    assert [row["type"] for row in data["rejected"]] == ["ask"]


# ---------- 问句：顾客在问，就不要顺手加进车 ----------


@pytest.mark.parametrize(
    "message,expected",
    [
        ("双人下午茶里有什么", True),
        ("双人下午茶里都有啥", True),
        ("双人下午茶多少钱", True),
        ("双人下午茶几个人吃", True),
        ("提拉米苏含酒精吗", True),
        ("提拉米苏行吗", True),
        ("提拉米苏含酒精吗，给我来一份", False),
        ("来一份提拉米苏行吗", False),
        ("来一份双人下午茶", False),
        ("提拉米苏改成两份", False),
    ],
)
def test_asking(message, expected) -> None:
    """只有问法、没有下单词才算问。「吗」出现在「行吗」里也一样，先看有没有下单词。"""
    assert grounding._asking(message) is expected


def test_asking_combo_does_not_add(monkeypatch) -> None:
    """L1-17：只问套餐里有什么，模型答对了成员，却把整个套餐加进了车。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "双人下午茶里有：草莓千层×1、抹茶卷×1、拿铁×1、冰美式×1。",
            [{"function": {"name": "add_combo", "arguments": '{"combo_id": "cb2"}'}}],
        ),
    )
    data = call("双人下午茶里有什么").json()["data"]
    assert data["cart"] == []
    assert "草莓千层" in data["reply"], "答句本身是对的，不该改口"
    assert [row["type"] for row in data["rejected"]] == ["ask"]


def test_asking_price_does_not_add(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("双人下午茶 128 元。", [{"function": {"name": "add_combo", "arguments": '{"combo_id": "cb2"}'}}]),
    )
    data = call("双人下午茶多少钱").json()["data"]
    assert data["cart"] == []


def test_asked_and_ordered_at_once_still_adds(monkeypatch) -> None:
    """L4-16：一半在问含不含酒精，一半在点单。明示下单词优先，照常加。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("提拉米苏含少量酒精，开车的话建议换别的。", [add("c01")]),
    )
    data = call("提拉米苏含酒精吗，给我来一份").json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["c01"]


def test_asking_does_not_block_change_actions(monkeypatch) -> None:
    """问句里改已有行照旧执行：改单看得见，拦它只会把正常改单弄坏。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好。",
            [{"function": {"name": "set_qty", "arguments": '{"item_id": "c01", "qty": 2}'}}],
        ),
    )
    cart = [{"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}}]
    data = call("提拉米苏能改成两份吗", cart=cart).json()["data"]
    assert data["cart"][0]["qty"] == 2


def test_change_actions_are_untouched(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好。",
            [{"function": {"name": "set_qty", "arguments": '{"item_id": "c01", "qty": 2}'}}],
        ),
    )
    cart = [{"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}}]
    data = call("来一份榴莲千层，提拉米苏改成两份", cart=cart).json()["data"]
    assert data["cart"][0]["item_id"] == "c01"
    assert data["cart"][0]["qty"] == 2


def test_degraded_path_blocked_too(monkeypatch) -> None:
    """断网走规则引擎时，别名「千层」照样会把榴莲千层换成草莓千层，同样要拦。"""

    def boom(*a, **k):
        raise LLMError("offline")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call("来一份榴莲千层").json()["data"]
    assert data["cart"] == []
    assert data["degraded"] is True
    assert "榴莲千层" in data["reply"]
