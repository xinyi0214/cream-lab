"""减加料测试。

「不要可可粉了」以前两种错法：整句听不懂，或者被当成再点一份提拉米苏。
加料在 set_spec 里是并集语义，塞进去只会被并成还要，所以另起一个 remove_addon。

定行按 docs/10 第 26 节：行指纹 → 商品唯一行 → 焦点 → 全车唯一命中 → 问一句。
"""

import pytest
from fastapi.testclient import TestClient

from app.ai import addon, fallback
from app.ai.llm import LLMReply
from app.main import app
from app.schemas import CartAction, CartLine, CartLineIn, CartRequest, Focus
from app.services import cart as cart_service

client = TestClient(app)

S01 = CartLine(
    key="c01|addon:奶油+可可粉|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=2,
    unit_price=37, line_total=74, spec={"sweet": ["标准"], "addon": ["奶油", "可可粉"]},
)
S02 = CartLine(
    key="c01|addon:奶油+可可粉|sweet:少糖", item_id="c01", name="提拉米苏", unit="份", qty=1,
    unit_price=37, line_total=37, spec={"sweet": ["少糖"], "addon": ["奶油", "可可粉"]},
)
D01 = CartLine(
    key="d01|addon:|size:中杯|temp:冰", item_id="d01", name="冰美式", unit="杯", qty=1,
    unit_price=22, line_total=22, spec={"size": ["中杯"], "temp": ["冰"], "addon": []},
)


def fake_reply(content="", tool_calls=None):
    return LLMReply(content=content, tool_calls=tool_calls or [], usage={"total_tokens": 100}, model="deepseek-chat")


def drop(addons, tool="remove_addon", key=None):
    import json

    body = {"addons": addons}
    if key:
        body["key"] = key
    return {"function": {"name": tool, "arguments": json.dumps(body, ensure_ascii=False)}}


def row(item_id="c01", qty=2, spec=None):
    return CartLineIn(item_id=item_id, qty=qty, spec=spec or {"sweet": ["标准"], "addon": ["奶油", "可可粉"]})


def run(actions, rows=None):
    return cart_service.execute(CartRequest(cart=rows or [row()], actions=actions))


def key_of(rows=None) -> str:
    return run([], rows).cart[0].key


# ---------- 执行端：真的减掉，只减那一样 ----------


def test_remove_one_keeps_the_rest_and_drops_price() -> None:
    result = run([CartAction(type="remove_addon", key=key_of(), addons=["可可粉"])])
    line = result.cart[0]
    assert line.spec["addon"] == ["奶油"]
    assert line.qty == 2  # 数量不动，减料不是删行
    assert line.unit_price == 35  # 可可粉加价 2 元退回
    assert result.totals.total == 70


def test_remove_all_addons() -> None:
    result = run([CartAction(type="remove_addon", key=key_of(), addons=["奶油", "可可粉"])])
    assert result.cart[0].spec["addon"] == []
    assert result.cart[0].unit_price == 32


def test_remove_not_added_says_so_and_keeps_cart() -> None:
    result = run([CartAction(type="remove_addon", key=key_of(), addons=["坚果碎"])])
    assert result.cart[0].spec["addon"] == ["奶油", "可可粉"]
    assert [issue.message for issue in result.rejected] == ["提拉米苏这份本来就没有 坚果碎"]


def test_unknown_addon_is_rejected() -> None:
    result = run([CartAction(type="remove_addon", key=key_of(), addons=["辣椒粉"])])
    assert result.cart[0].spec["addon"] == ["奶油", "可可粉"]
    assert "辣椒粉" in result.rejected[0].message


def test_stale_key_is_rejected() -> None:
    result = run([CartAction(type="remove_addon", key="d01|addon:|size:大杯", addons=["可可粉"])])
    assert [issue.message for issue in result.rejected] == ["购物车里找不到这一项"]


def test_item_without_addons_is_rejected() -> None:
    rows = [CartLineIn(item_id="d01", qty=1, spec={"temp": ["冰"], "size": ["中杯"], "addon": []})]
    key = run([], rows).cart[0].key
    result = run([CartAction(type="remove_addon", key=key, addons=["可可粉"])], rows)
    assert result.rejected[0].message == "冰美式没有可以去掉的选项"


# ---------- 原话识别：否定的是加料，不是整行 ----------


@pytest.mark.parametrize(
    "message,expected",
    [
        ("不要可可粉了", ["可可粉"]),
        ("可可粉不要了", ["可可粉"]),
        ("不加可可粉", ["可可粉"]),
        ("提拉米苏不要可可粉", ["可可粉"]),
        ("提拉米苏不加坚果碎", ["坚果碎"]),
        ("提拉米苏别放可可粉", ["可可粉"]),
    ],
)
def test_fallback_finds_dropped_addon(message, expected) -> None:
    actions, _ = fallback.parse(message, [S01, D01], Focus(item_id="c01", key=S01.key, qty=2))
    assert actions == [{"type": "remove_addon", "addons": expected}]


def test_fallback_does_not_drop_when_removing_the_item() -> None:
    actions, _ = fallback.parse("提拉米苏不要了", [S01, D01], Focus(item_id="c01", key=S01.key, qty=2))
    assert actions == [{"type": "remove_item", "key": S01.key}]


def test_addon_name_inside_item_name_is_not_a_drop() -> None:
    """「不要草莓千层」说的是那款商品，不能把草莓这个加料减掉。"""
    assert fallback._drop_addons("不要草莓千层") == []
    assert fallback._drop_addons("不要草莓了") == ["草莓"]


# ---------- 定行：焦点优先，唯一命中才兜底 ----------


def test_resolve_uses_focus() -> None:
    actions = [{"type": "remove_addon", "addons": ["可可粉"]}]
    kept, ask, note = addon.resolve(actions, [S01, D01], Focus(item_id="c01", key=S01.key, qty=2))
    assert kept[0]["key"] == S01.key and ask == "" and "提拉米苏" in note


def test_resolve_falls_back_to_single_holder() -> None:
    """焦点漂到冰美式、车里只有一份加过可可粉，减的是那一份。"""
    actions = [{"type": "remove_addon", "addons": ["可可粉"]}]
    kept, ask, _ = addon.resolve(actions, [S01, D01], Focus(item_id="d01", key=D01.key, qty=1))
    assert kept[0]["key"] == S01.key and ask == ""


def test_resolve_asks_when_two_rows_hold_it() -> None:
    actions = [{"type": "remove_addon", "addons": ["可可粉"]}]
    kept, ask, _ = addon.resolve(actions, [S01, S02], None)
    assert kept == []
    assert "哪一份" in ask


def test_resolve_says_nobody_has_it() -> None:
    actions = [{"type": "remove_addon", "addons": ["可可粉"]}]
    kept, ask, _ = addon.resolve(actions, [D01], None)
    assert kept == [] and "都没加" in ask


def test_resolve_keeps_explicit_key() -> None:
    actions = [{"type": "remove_addon", "key": S02.key, "addons": ["可可粉"]}]
    kept, ask, _ = addon.resolve(actions, [S01, S02], None)
    assert kept[0]["key"] == S02.key and ask == ""


# ---------- 端到端 ----------


def test_http_remove_addon_without_key_lands_on_focus(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好，可可粉去掉了。", [drop(["可可粉"])]),
    )
    cart = [
        {"item_id": "c01", "qty": 2, "spec": {"sweet": ["标准"], "addon": ["奶油", "可可粉"]}},
        {"item_id": "d01", "qty": 1, "spec": {"temp": ["冰"], "size": ["中杯"], "addon": []}},
    ]
    data = client.post(
        "/api/chat",
        json={"message": "不要可可粉了", "cart": cart, "history": [], "focus": {"item_id": "d01", "qty": 1}},
    ).json()["data"]
    lines = {line["key"].split("|")[0]: line for line in data["cart"]}
    assert lines["c01"]["spec"]["addon"] == ["奶油"]
    assert lines["d01"]["item_id"] == "d01"
    assert "可可粉" in data["reply"]


def test_http_ambiguous_ask_leaves_cart_untouched(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好，去掉了。", [drop(["可可粉"])]),
    )
    cart = [
        {"item_id": "c01", "qty": 2, "spec": {"sweet": ["标准"], "addon": ["奶油", "可可粉"]}},
        {"item_id": "c01", "qty": 1, "spec": {"sweet": ["少糖"], "addon": ["奶油", "可可粉"]}},
    ]
    data = client.post(
        "/api/chat", json={"message": "不要可可粉了", "cart": cart, "history": []}
    ).json()["data"]
    assert [line["spec"]["addon"] for line in data["cart"]] == [["奶油", "可可粉"], ["奶油", "可可粉"]]
    assert "哪一份" in data["reply"]


# ---------- combo_id 定位：只在套餐那一行里减料 ----------


def test_resolve_scopes_to_combo_id() -> None:
    standalone = CartLine(
        key="c01|-|addon:奶油+可可粉|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=1,
        unit_price=37, line_total=37, spec={"sweet": ["标准"], "addon": ["奶油", "可可粉"]},
    )
    combo_row = CartLine(
        key="c01|cb1|addon:奶油+可可粉|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=1,
        unit_price=37, line_total=37, spec={"sweet": ["标准"], "addon": ["奶油", "可可粉"]}, combo_id="cb1",
    )
    actions = [{"type": "remove_addon", "addons": ["可可粉"], "combo_id": "cb1"}]
    kept, ask, _note = addon.resolve(actions, [standalone, combo_row], None)
    assert ask == ""
    assert kept[0]["key"] == combo_row.key and kept[0]["combo_id"] == "cb1"


def test_resolve_combo_only_asks_when_two_members_hold_it() -> None:
    a = CartLine(
        key="c02|cb2|addon:奶油|sweet:标准", item_id="c02", name="草莓千层", unit="份", qty=1,
        unit_price=33, line_total=33, spec={"sweet": ["标准"], "addon": ["奶油"]}, combo_id="cb2",
    )
    b = CartLine(
        key="c03|cb2|addon:奶油|sweet:标准", item_id="c03", name="抹茶卷", unit="份", qty=1,
        unit_price=30, line_total=30, spec={"sweet": ["标准"], "addon": ["奶油"]}, combo_id="cb2",
    )
    actions = [{"type": "remove_addon", "addons": ["奶油"], "combo_id": "cb2"}]
    kept, ask, _note = addon.resolve(actions, [a, b], None)
    assert kept == [] and "哪一份" in ask


def test_reword_keeps_combo_id_on_converted_action() -> None:
    cake = CartLine(
        key="w01|cb4|deco:生日牌+蜡烛|sweet:标准", item_id="w01", name="六寸草莓奶油蛋糕", unit="个",
        qty=1, unit_price=168, line_total=168,
        spec={"deco": ["生日牌", "蜡烛"], "sweet": ["标准"]}, combo_id="cb4",
    )
    actions = [{"type": "set_spec", "combo_id": "cb4", "spec": {"deco": ["生日牌"]}}]
    out, reply, _note = addon.reword(actions, "蜡烛不要了", [cake], None)
    assert out == [{"type": "remove_addon", "key": cake.key, "addons": ["蜡烛"], "combo_id": "cb4"}]
    assert reply == "六寸草莓奶油蛋糕去掉了蜡烛"


def test_http_remove_addon_with_combo_id_only_edits_combo_row(monkeypatch) -> None:
    rows = [
        {"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": ["奶油", "可可粉"]}},
        {"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": ["奶油", "可可粉"]}, "combo_id": "cb1"},
        {"item_id": "d02", "qty": 1, "combo_id": "cb1"},
    ]
    tool = {"function": {"name": "remove_addon",
                         "arguments": '{"item_id": "c01", "combo_id": "cb1", "addons": ["可可粉"]}'}}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("单人下午茶里的提拉米苏去掉了可可粉。", [tool]),
    )
    data = client.post(
        "/api/chat",
        json={"message": "单人下午茶里的提拉米苏不要可可粉了", "cart": rows, "history": []},
    ).json()["data"]
    standalone = next(row for row in data["cart"] if row.get("combo_id") is None)
    combo_row = next(row for row in data["cart"] if row.get("combo_id") == "cb1" and row["item_id"] == "c01")
    assert standalone["spec"]["addon"] == ["奶油", "可可粉"]
    assert combo_row["spec"]["addon"] == ["奶油"]
    assert "提拉米苏" in data["reply"]
