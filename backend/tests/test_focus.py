"""指代对齐测试。L2-03 的错因不在词表，在上下文：顾客没说点哪样，模型替他选错了一行。

规则只有一条：纯指代句的加购，商品和规格都以焦点行为准，数量按话里说的。
光指代不够，话里还得没有商品名、没有品类、没有规格口味，否则那是在挑新的。
"""

import pytest
from fastapi.testclient import TestClient

from app.ai import fallback, focus, prompts
from app.ai.llm import LLMReply
from app.main import app
from app.schemas import CartAction, CartLine, CartRequest, Focus
from app.services import cart as cart_service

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


# ---------- 焦点是套餐：再来一份加整套 ----------


def combo_lines(combo_id="cb1"):
    """按真实加购路径展开一份套餐，拿到的行和线上一致。"""
    result = cart_service.execute(CartRequest(actions=[CartAction(type="add_combo", combo_id=combo_id)]))
    return result.cart


def combo_focus(lines, combo_id="cb1"):
    first = lines[0]
    return Focus(item_id=first.item_id, key=first.key, qty=1, combo_id=combo_id)


def test_combo_name_is_not_pure_reference() -> None:
    """点了套餐名就不算纯指代，不能拿上一轮的焦点顶替。"""
    assert focus._pure("单人下午茶再来一份") is False
    assert focus._pure("双人下午茶来个一样的") is False
    assert focus._pure("再来一份") is True


def test_combo_focus_adds_whole_set() -> None:
    lines = combo_lines()
    actions, reply = fallback.parse("再来一份", lines, combo_focus(lines))
    assert actions == [{"type": "add_combo", "combo_id": "cb1"}]
    assert "单人下午茶" in reply and "1份" in reply


def test_combo_focus_two_sets_come_as_two_actions() -> None:
    lines = combo_lines()
    actions, reply = fallback.parse("再来两份", lines, combo_focus(lines))
    assert actions == [{"type": "add_combo", "combo_id": "cb1"}, {"type": "add_combo", "combo_id": "cb1"}]
    assert "2份" in reply


def test_named_combo_overrides_combo_focus() -> None:
    """原话点名另一套套餐，按原话加，不拿焦点里的套餐顶替。"""
    lines = combo_lines()
    actions, _reply = fallback.parse("双人下午茶再来一份", lines, combo_focus(lines))
    assert actions == [{"type": "add_combo", "combo_id": "cb2"}]


def test_combo_focus_gone_asks_instead_of_adding_standalone() -> None:
    lines = combo_lines()
    first = lines[0]
    ghost = Focus(item_id=first.item_id, key=first.key, qty=1, combo_id="cb1")
    actions, reply = fallback.parse("再来一份", [], ghost)
    assert actions == [] and "空的" in reply

    other = [CartLine(
        key="d01|addon:|size:中杯|temp:冰", item_id="d01", name="冰美式", unit="杯", qty=1,
        unit_price=22, line_total=22, spec={"temp": ["冰"], "size": ["中杯"], "addon": []},
    )]
    actions, reply = fallback.parse("再来一份", other, ghost)
    assert actions == [] and "冰美式" in reply


def test_combo_focus_aligns_first_item_to_whole_set() -> None:
    """模型只加了套餐里第一样，对齐层要改回整套并换话术。"""
    lines = combo_lines()
    actions = [{"type": "add_item", "item_id": "c01", "qty": 1, "spec": lines[0].spec}]
    out, reply, moved = focus.align(actions, "再来一份", lines, combo_focus(lines))
    assert out == [{"type": "add_combo", "combo_id": "cb1"}]
    assert "单人下午茶" in reply
    assert moved == "c01→cb1"


def test_focus_text_for_combo_asks_for_add_combo() -> None:
    lines = combo_lines()
    text = prompts.focus_text(combo_focus(lines), lines)
    assert "单人下午茶" in text
    assert "add_combo" in text and "cb1" in text
    assert "一整套" in text


def test_focus_text_combo_gone_is_flagged() -> None:
    lines = combo_lines()
    ghost = combo_focus(lines)
    text = prompts.focus_text(ghost, [])
    assert "单人下午茶" in text and "不在购物车里" in text


def test_http_combo_focus_turn_adds_whole_set(monkeypatch) -> None:
    """端到端：套餐在车里，焦点记着套餐；模型只给 add_item，最终整车两样各加一份。"""
    lines = combo_lines()
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in lines
    ]
    focus_row = {"item_id": lines[0].item_id, "key": lines[0].key, "qty": 1, "combo_id": "cb1"}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好，再加一份。", [add("c01")]),
    )
    data = client.post(
        "/api/chat",
        json={"message": "再来一份", "cart": cart, "history": [], "focus": focus_row},
    ).json()["data"]
    assert sorted((row["item_id"], row["qty"]) for row in data["cart"]) == [("c01", 2), ("d02", 2)]
    assert all(row["combo_id"] == "cb1" for row in data["cart"])
    assert "单人下午茶" in data["reply"]
    assert "提拉米苏" not in data["reply"]
    assert data["focus"]["combo_id"] == "cb1"


# ---------- 套餐焦点：删单与改量也按 combo_id 落整套 ----------


def test_combo_focus_remove_deletes_whole_set() -> None:
    lines = combo_lines()
    actions, reply = fallback.parse("那个不要了", lines, combo_focus(lines))
    assert actions == [{"type": "remove_item", "combo_id": "cb1"}]
    assert "单人下午茶" in reply


def test_named_combo_remove_deletes_whole_set() -> None:
    lines = combo_lines()
    actions, reply = fallback.parse("单人下午茶不要了", lines, None)
    assert actions == [{"type": "remove_item", "combo_id": "cb1"}]
    assert "单人下午茶" in reply


def test_combo_focus_set_qty_changes_whole_set() -> None:
    lines = combo_lines()
    actions, reply = fallback.parse("改成两份", lines, combo_focus(lines))
    assert actions == [{"type": "set_qty", "combo_id": "cb1", "qty": 2}]
    assert "单人下午茶" in reply


def test_named_combo_set_qty_changes_whole_set() -> None:
    lines = combo_lines()
    actions, reply = fallback.parse("单人下午茶改成两份", lines, None)
    assert actions == [{"type": "set_qty", "combo_id": "cb1", "qty": 2}]
    assert "单人下午茶" in reply


def test_combo_focus_remove_spec_still_targets_line_not_combo() -> None:
    """点名套餐里某一样时还是单行操作，不能把整套删掉。"""
    lines = combo_lines()
    actions, _reply = fallback.parse("拿铁不要了", lines, combo_focus(lines))
    assert actions == [{"type": "remove_item", "key": lines[1].key}]


def test_focus_text_for_combo_asks_for_combo_level_remove_and_qty() -> None:
    lines = combo_lines()
    text = prompts.focus_text(combo_focus(lines), lines)
    assert "remove_item" in text and "set_qty" in text
    assert "combo_id" in text and "qty" in text


def test_http_combo_focus_remove_turn_deletes_whole_set(monkeypatch) -> None:
    """端到端：模型传 remove_item combo_id，整套删掉且焦点仍记着这个套餐。"""
    lines = combo_lines()
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in lines
    ]
    focus_row = {"item_id": lines[0].item_id, "key": lines[0].key, "qty": 1, "combo_id": "cb1"}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好，给你去掉了。",
            [{"function": {"name": "remove_item", "arguments": '{"combo_id": "cb1"}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "那个不要了", "cart": cart, "history": [], "focus": focus_row},
    ).json()["data"]
    assert data["cart"] == []
    assert data["focus"]["combo_id"] == "cb1"
    assert "单人下午茶" in data["reply"]


def test_http_combo_focus_set_qty_turn_changes_whole_set(monkeypatch) -> None:
    lines = combo_lines()
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in lines
    ]
    focus_row = {"item_id": lines[0].item_id, "key": lines[0].key, "qty": 1, "combo_id": "cb1"}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好，改好了。",
            [{"function": {"name": "set_qty", "arguments": '{"combo_id": "cb1", "qty": 2}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "改成两份", "cart": cart, "history": [], "focus": focus_row},
    ).json()["data"]
    assert sorted((row["item_id"], row["qty"]) for row in data["cart"]) == [("c01", 2), ("d02", 2)]
    assert data["focus"]["combo_id"] == "cb1"
    assert "单人下午茶" in data["reply"]


# ---------- 套餐拆散后改量：动作仍落整套，由服务端补齐 ----------


def test_broken_combo_named_set_qty_still_targets_whole_set() -> None:
    """套餐被删得只剩提拉米苏，点名套餐改量仍发 set_qty combo_id，不顺着剩余行改单行。"""
    lines = [line for line in combo_lines("cb1") if line.item_id == "c01"]
    actions, reply = fallback.parse("单人下午茶改成两份", lines, None)
    assert actions == [{"type": "set_qty", "combo_id": "cb1", "qty": 2}]
    assert "单人下午茶" in reply


def test_http_named_combo_set_qty_restores_broken_combo(monkeypatch) -> None:
    """端到端：套餐被删掉拿铁后点名改两份，服务端补回拿铁并恢复套餐折扣。"""
    broken = cart_service.execute(
        CartRequest(
            actions=[
                CartAction(type="add_combo", combo_id="cb1"),
                CartAction(type="remove_item", item_id="d02"),
            ]
        )
    )
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in broken.cart
    ]
    assert broken.totals.discount == 0
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply(""))
    data = client.post(
        "/api/chat",
        json={"message": "单人下午茶改成两份", "cart": cart, "history": []},
    ).json()["data"]
    assert sorted((row["item_id"], row["qty"]) for row in data["cart"]) == [("c01", 2), ("d02", 2)]
    assert all(row["combo_id"] == "cb1" for row in data["cart"])
    assert data["totals"]["discount"] == 12
    assert "单人下午茶" in data["reply"]
    assert not any("拆开" in w["message"] for w in data["warnings"])


# ---------- 套餐拆散后再来一份：规则与端到端都落整套 ----------


def test_broken_combo_focus_add_still_targets_whole_set() -> None:
    """套餐删得只剩提拉米苏，焦点仍是套餐时「再来一份」仍发 add_combo，不顺着单车行加单品。"""
    lines = [line for line in combo_lines("cb1") if line.item_id == "c01"]
    actions, reply = fallback.parse("再来一份", lines, combo_focus(lines))
    assert actions == [{"type": "add_combo", "combo_id": "cb1"}]
    assert "单人下午茶" in reply


def test_http_named_combo_add_absorbs_broken_rows(monkeypatch) -> None:
    """端到端：删掉拿铁后点名套餐再来一份，服务端把旧提拉米苏并入两套，折扣恢复。"""
    broken = cart_service.execute(
        CartRequest(
            actions=[
                CartAction(type="add_combo", combo_id="cb1"),
                CartAction(type="remove_item", item_id="d02"),
            ]
        )
    )
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in broken.cart
    ]
    assert broken.totals.discount == 0
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply(""))
    data = client.post(
        "/api/chat",
        json={"message": "单人下午茶再来一份", "cart": cart, "history": []},
    ).json()["data"]
    assert sorted((row["item_id"], row["qty"]) for row in data["cart"]) == [("c01", 2), ("d02", 2)]
    assert all(row["combo_id"] == "cb1" for row in data["cart"])
    assert data["totals"]["discount"] == 12
    assert data["totals"]["total"] == 100
    assert data["focus"]["combo_id"] == "cb1"
    assert "单人下午茶" in data["reply"]
    assert not any("拆开" in w["message"] for w in data["warnings"])


# ---------- 套餐里的某一样改规格 / 减料：按 combo_id 定位到那一行 ----------


def test_named_combo_member_set_spec_targets_combo_row() -> None:
    """点名套餐里的拿铁改规格：只动套餐那一行，带 combo_id，不顺手再加一套套餐。"""
    lines = combo_lines()
    actions, _reply = fallback.parse("单人下午茶里的拿铁换成冰的", lines, None)
    assert actions == [{
        "type": "set_spec", "key": lines[1].key, "spec": {"temp": ["冰"]}, "combo_id": "cb1",
    }]


def test_focus_combo_member_set_spec_skips_standalone_row() -> None:
    """车里还有单点的拿铁：焦点在套餐上时说「拿铁换成冰的」只改套餐那一行。"""
    base = cart_service.execute(CartRequest(actions=[
        CartAction(type="add_item", item_id="d02", qty=1),
        CartAction(type="add_combo", combo_id="cb1"),
    ]))
    standalone = next(line for line in base.cart if line.combo_id is None)
    combo_row = next(line for line in base.cart if line.item_id == "d02" and line.combo_id == "cb1")
    focus = Focus(item_id="d02", key=combo_row.key, qty=1, combo_id="cb1")
    actions, _ = fallback.parse("拿铁换成冰的", base.cart, focus)
    assert actions == [{
        "type": "set_spec", "key": combo_row.key, "spec": {"temp": ["冰"]}, "combo_id": "cb1",
    }]
    assert actions[0]["key"] != standalone.key


def test_named_combo_member_remove_addon_carries_combo_id() -> None:
    lines = combo_lines()
    actions, _ = fallback.parse("单人下午茶里的提拉米苏不要可可粉了", lines, None)
    assert actions == [{"type": "remove_addon", "addons": ["可可粉"], "combo_id": "cb1"}]


def test_focus_combo_no_item_name_unique_spec_targets_that_row() -> None:
    """焦点在套餐上、没点商品名，套餐里只有拿铁能改温度，就落拿铁那一行。"""
    lines = combo_lines()
    actions, _ = fallback.parse("换成冰的", lines, combo_focus(lines))
    assert actions == [{
        "type": "set_spec", "key": lines[1].key, "spec": {"temp": ["冰"]}, "combo_id": "cb1",
    }]


def test_http_set_spec_with_combo_id_only_edits_combo_row(monkeypatch) -> None:
    """端到端：模型给 set_spec 带 combo_id + item_id，只改套餐那一行，单点拿铁不动。"""
    base = cart_service.execute(CartRequest(actions=[
        CartAction(type="add_item", item_id="d02", qty=1),
        CartAction(type="add_combo", combo_id="cb1"),
    ]))
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in base.cart
    ]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "单人下午茶里的拿铁换成冰的了。",
            [{"function": {"name": "set_spec",
                           "arguments": '{"item_id": "d02", "combo_id": "cb1", "spec": {"temp": ["冰"]}}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "单人下午茶里的拿铁换成冰的", "cart": cart, "history": []},
    ).json()["data"]
    standalone = next(row for row in data["cart"] if row["item_id"] == "d02" and row.get("combo_id") is None)
    combo_row = next(row for row in data["cart"] if row["item_id"] == "d02" and row.get("combo_id") == "cb1")
    assert standalone["spec"]["temp"] == ["热"]
    assert combo_row["spec"]["temp"] == ["冰"]
    assert data["totals"]["discount"] == 6
    assert data["focus"]["combo_id"] is None


def test_http_set_spec_accepts_combo_name_as_combo_id(monkeypatch) -> None:
    """模型把套餐名填进 combo_id：认得出就换回 cb1，照样定位到套餐里那一行。"""
    lines = combo_lines()
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in lines
    ]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "单人下午茶里的拿铁改成冰的了。",
            [{"function": {"name": "set_spec",
                           "arguments": '{"item_id": "d02", "combo_id": "单人下午茶", "spec": {"temp": ["冰"]}}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "单人下午茶里的拿铁换成冰的", "cart": cart, "history": []},
    ).json()["data"]
    combo_row = next(row for row in data["cart"] if row["item_id"] == "d02")
    assert combo_row["spec"]["temp"] == ["冰"]
    assert combo_row["combo_id"] == "cb1"
    assert data["totals"]["discount"] == 6


def test_http_remove_item_with_combo_and_item_id_keeps_other_members(monkeypatch) -> None:
    """模型把 item_id 和 combo_id 一起塞进 remove_item：是删套餐里那一行，不能删整套。"""
    lines = combo_lines()
    cart = [
        {"item_id": line.item_id, "qty": line.qty, "spec": line.spec, "combo_id": line.combo_id}
        for line in lines
    ]
    focus_row = {"item_id": lines[0].item_id, "key": lines[0].key, "qty": 1, "combo_id": "cb1"}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "拿铁不要了。",
            [{"function": {"name": "remove_item",
                           "arguments": '{"item_id": "d02", "combo_id": "cb1"}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "拿铁不要了", "cart": cart, "history": [], "focus": focus_row},
    ).json()["data"]
    assert [row["item_id"] for row in data["cart"]] == ["c01"]
    assert data["totals"]["discount"] == 0


def test_http_set_spec_without_target_uses_live_focus(monkeypatch) -> None:
    """模型只给 set_spec 的 spec 没给行：焦点还活着就落焦点行，不信口拒绝说改好了。"""
    base = cart_service.execute(CartRequest(actions=[CartAction(type="add_item", item_id="c01", qty=1)]))
    row = base.cart[0]
    cart = [{"item_id": row.item_id, "qty": row.qty, "spec": row.spec, "combo_id": row.combo_id}]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "改好了。",
            [{"function": {"name": "set_spec", "arguments": '{"spec": {"addon": ["可可粉"]}}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "再加点可可粉", "cart": cart, "history": [],
              "focus": {"item_id": "c01", "key": row.key, "qty": 1}},
    ).json()["data"]
    assert data["cart"][0]["spec"]["addon"] == ["可可粉"]
    assert "提拉米苏" in data["reply"]
    assert not data["rejected"]


def test_http_set_spec_without_target_or_focus_uses_unique_supporting_row(monkeypatch) -> None:
    base = cart_service.execute(CartRequest(actions=[CartAction(type="add_item", item_id="c01", qty=1)]))
    row = base.cart[0]
    cart = [{"item_id": row.item_id, "qty": row.qty, "spec": row.spec, "combo_id": row.combo_id}]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "提拉米苏加了可可粉。",
            [{"function": {"name": "set_spec", "arguments": '{"spec": {"addon": ["可可粉"]}}'}}],
        ),
    )
    data = client.post(
        "/api/chat",
        json={"message": "加点可可粉", "cart": cart, "history": []},
    ).json()["data"]
    assert data["cart"][0]["spec"]["addon"] == ["可可粉"]
    assert not data["rejected"]
