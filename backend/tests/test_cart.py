"""M2 购物车与动作协议测试。重点：金额只认服务端、非法动作不弄崩整单。"""

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import CartAction, CartLineIn, CartRequest
from app.services.cart import execute

client = TestClient(app)


def run(cart=None, actions=None):
    return execute(CartRequest(cart=cart or [], actions=actions or []))


# ---------- 接口 ----------


def test_cart_endpoint_shape() -> None:
    resp = client.post("/api/cart", json={"cart": [], "actions": [{"type": "add_item", "item_id": "c01", "qty": 1}]})
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert set(body["data"].keys()) == {"cart", "totals", "rejected", "warnings", "checkout"}


def test_unknown_action_type_is_refused() -> None:
    resp = client.post("/api/cart", json={"cart": [], "actions": [{"type": "drop_table", "item_id": "c01"}]})
    assert resp.status_code == 422


# ---------- 加购与合并 ----------


def test_add_one_item() -> None:
    result = run(actions=[CartAction(type="add_item", item_id="c01", qty=1)])
    assert len(result.cart) == 1
    line = result.cart[0]
    assert line.item_id == "c01"
    assert line.unit_price == 32
    assert result.totals.count == 1
    assert result.totals.total == 32


def test_add_with_toppings_raises_price() -> None:
    action = CartAction(type="add_item", item_id="c01", qty=1, spec={"sweet": ["标准"], "addon": ["奶油", "坚果碎"]})
    result = run(actions=[action])
    assert result.cart[0].unit_price == 39
    assert result.warnings == []


def test_add_same_spec_merges() -> None:
    action = CartAction(type="add_item", item_id="c01", qty=2, spec={"sweet": ["少糖"], "addon": ["奶油"]})
    result = run(actions=[action, action])
    assert len(result.cart) == 1
    assert result.cart[0].qty == 4
    assert result.totals.total == 140


def test_spec_order_does_not_split_lines() -> None:
    first = CartAction(type="add_item", item_id="c01", qty=1, spec={"sweet": ["标准"], "addon": ["奶油", "坚果碎"]})
    second = CartAction(type="add_item", item_id="c01", qty=1, spec={"addon": ["坚果碎", "奶油"], "sweet": ["标准"]})
    result = run(actions=[first, second])
    assert len(result.cart) == 1
    assert result.cart[0].qty == 2


def test_different_spec_keeps_separate_lines() -> None:
    first = CartAction(type="add_item", item_id="c01", qty=1, spec={"sweet": ["标准"]})
    second = CartAction(type="add_item", item_id="c01", qty=1, spec={"sweet": ["少糖"]})
    result = run(actions=[first, second])
    assert len(result.cart) == 2


# ---------- 改单 ----------


def test_set_qty_changes_line() -> None:
    cart = [CartLineIn(item_id="c01", qty=1, spec={"sweet": ["标准"]})]
    result = run(cart=cart, actions=[CartAction(type="set_qty", item_id="c01", qty=3)])
    assert result.cart[0].qty == 3
    assert result.cart[0].line_total == 96


def test_set_qty_zero_removes_line() -> None:
    cart = [CartLineIn(item_id="c01", qty=2, spec={"sweet": ["标准"]})]
    result = run(cart=cart, actions=[CartAction(type="set_qty", item_id="c01", qty=0)])
    assert result.cart == []
    assert result.totals.total == 0


def test_remove_item() -> None:
    cart = [CartLineIn(item_id="c01", qty=2, spec={"sweet": ["标准"]})]
    result = run(cart=cart, actions=[CartAction(type="remove_item", item_id="c01")])
    assert result.cart == []


def test_clear_cart() -> None:
    cart = [CartLineIn(item_id="c01", qty=1), CartLineIn(item_id="d01", qty=2)]
    result = run(cart=cart, actions=[CartAction(type="clear_cart")])
    assert result.cart == []
    assert result.totals.count == 0


def test_checkout_flag() -> None:
    cart = [CartLineIn(item_id="c01", qty=1)]
    result = run(cart=cart, actions=[CartAction(type="checkout")])
    assert result.checkout is True
    assert result.totals.total == 32


def test_empty_cart_checkout_is_rejected() -> None:
    """空车不认结账：不置位、留一条记录，不能假装下了一单。"""
    result = run(actions=[CartAction(type="checkout")])
    assert result.checkout is False
    assert [row.type for row in result.rejected] == ["checkout"]
    assert "空" in result.rejected[0].message


def test_add_then_checkout_in_one_batch_still_checks_out() -> None:
    """同一批里先加再加购再结账，按顺序执行时车已经不空，照常放行。"""
    result = run(actions=[CartAction(type="add_item", item_id="c01", qty=1), CartAction(type="checkout")])
    assert result.checkout is True
    assert len(result.cart) == 1


# ---------- 三道闸 ----------


def test_unknown_item_rejected() -> None:
    result = run(actions=[CartAction(type="add_item", item_id="龙虾堡", qty=1)])
    assert result.cart == []
    assert len(result.rejected) == 1
    assert "龙虾堡" in result.rejected[0].message


def test_unknown_spec_key_falls_back() -> None:
    action = CartAction(type="add_item", item_id="c01", qty=1, spec={"辣度": ["特辣"]})
    result = run(actions=[action])
    assert "辣度" not in result.cart[0].spec
    assert result.cart[0].spec["sweet"] == ["标准"]
    assert result.warnings


def test_invalid_spec_option_falls_back_to_default() -> None:
    action = CartAction(type="add_item", item_id="c01", qty=1, spec={"sweet": ["变态甜"]})
    result = run(actions=[action])
    assert result.cart[0].spec["sweet"] == ["标准"]
    assert any("甜度" in w.message for w in result.warnings)


def test_single_group_with_two_values_is_corrected() -> None:
    action = CartAction(type="add_item", item_id="c01", qty=1, spec={"sweet": ["标准", "少糖"]})
    result = run(actions=[action])
    assert result.cart[0].spec["sweet"] == ["标准"]
    assert result.warnings


def test_multi_group_over_limit_is_trimmed() -> None:
    action = CartAction(type="add_item", item_id="c01", qty=1, spec={"addon": ["奶油", "可可粉", "坚果碎"]})
    result = run(actions=[action])
    assert len(result.cart[0].spec["addon"]) == 2
    assert result.warnings


def test_bad_qty_rejected() -> None:
    for qty in (0, -1, 200):
        result = run(actions=[CartAction(type="add_item", item_id="c01", qty=qty)])
        assert result.cart == []
        assert result.rejected


def test_set_qty_missing_line_rejected() -> None:
    result = run(actions=[CartAction(type="set_qty", item_id="c01", qty=2)])
    assert result.rejected
    assert result.cart == []


def test_client_price_is_ignored() -> None:
    resp = client.post(
        "/api/cart",
        json={"cart": [{"item_id": "c01", "qty": 1, "unit_price": 0.01, "line_total": 0.01}], "actions": []},
    )
    data = resp.json()["data"]
    assert data["cart"][0]["unit_price"] == 32
    assert data["totals"]["total"] == 32


def test_cart_line_with_unknown_item_is_dropped() -> None:
    result = run(cart=[CartLineIn(item_id="不存在的商品", qty=1)])
    assert result.cart == []
    assert result.rejected


# ---------- 合计 ----------


def test_totals_across_categories() -> None:
    cart = [
        CartLineIn(item_id="c01", qty=2, spec={"sweet": ["标准"], "addon": ["奶油", "坚果碎"]}),
        CartLineIn(item_id="c02", qty=1, spec={"sweet": ["少糖"]}),
    ]
    result = run(cart=cart)
    assert result.totals.count == 3
    assert result.totals.total == 116


def test_empty_cart_totals_zero() -> None:
    result = run()
    assert result.totals.count == 0
    assert result.totals.total == 0
    assert result.cart == []


# ---------- 套餐按 combo_id 删改整组 ----------


def combo_cart(combo_id="cb1"):
    return run(actions=[CartAction(type="add_combo", combo_id=combo_id)])


def test_remove_item_by_combo_removes_all_expanded_rows() -> None:
    result = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="add_item", item_id="d01", qty=1),
            CartAction(type="remove_item", combo_id="cb1"),
        ]
    )
    assert [line.item_id for line in result.cart] == ["d01"]
    assert result.rejected == []


def test_set_qty_by_combo_scales_each_component_by_its_pick_qty() -> None:
    """四人分享一套里蛋挞 4 个、拿铁 2 杯；改成两套是各按比例翻倍，不是全改成 2。"""
    result = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb4"),
            CartAction(type="set_qty", combo_id="cb4", qty=2),
        ]
    )
    got = {line.item_id: line.qty for line in result.cart}
    assert got == {"w01": 2, "d02": 4, "t01": 8}


def test_set_qty_by_combo_zero_removes_whole_combo() -> None:
    result = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="set_qty", combo_id="cb1", qty=0),
        ]
    )
    assert result.cart == []
    assert result.totals.total == 0


def test_combo_target_missing_is_rejected() -> None:
    for action in (
        CartAction(type="remove_item", combo_id="cb1"),
        CartAction(type="set_qty", combo_id="cb1", qty=2),
    ):
        result = run(actions=[action])
        assert result.cart == []
        assert [issue.type for issue in result.rejected] == [action.type]


def test_set_qty_by_combo_over_line_limit_keeps_cart_unchanged() -> None:
    """蛋挞一份 4 个，25 套会超过单行上限 99；整条拒绝，不能改一半留半截。"""
    result = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb4"),
            CartAction(type="set_qty", combo_id="cb4", qty=25),
        ]
    )
    got = {line.item_id: line.qty for line in result.cart}
    assert got == {"w01": 1, "d02": 2, "t01": 4}
    assert any("单行数量不能超过" in issue.message for issue in result.rejected)


# ---------- 套餐被拆散后改量补全整套、恢复折扣 ----------


def _rows_of(cart):
    return [
        CartLineIn(item_id=line.item_id, qty=line.qty, spec=line.spec, combo_id=line.combo_id)
        for line in cart
    ]


def test_broken_combo_has_no_discount_until_restored() -> None:
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="remove_item", item_id="d02"),
        ]
    )
    assert [(line.item_id, line.qty) for line in step.cart] == [("c01", 1)]
    assert step.totals.discount == 0
    assert any("拆开" in w.message for w in step.warnings)

    restored = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="set_qty", combo_id="cb1", qty=1)],
    )
    fresh = run(actions=[CartAction(type="add_combo", combo_id="cb1")])
    assert [(line.item_id, line.qty) for line in restored.cart] == [("c01", 1), ("d02", 1)]
    assert restored.totals.discount == fresh.totals.discount == 6
    assert restored.totals.total == fresh.totals.total == 50
    assert restored.warnings == []
    assert restored.rejected == []
    # 补回来的拿铁用默认规格，指纹和第一次展开时一致
    assert restored.cart[0].key == fresh.cart[0].key
    assert restored.cart[1].key == fresh.cart[1].key
    assert restored.cart[1].spec == fresh.cart[1].spec


def test_broken_combo_restores_at_scaled_qty() -> None:
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="remove_item", item_id="d02"),
        ]
    )
    restored = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="set_qty", combo_id="cb1", qty=2)],
    )
    fresh = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="add_combo", combo_id="cb1"),
        ]
    )
    got = sorted((line.item_id, line.qty) for line in restored.cart)
    want = sorted((line.item_id, line.qty) for line in fresh.cart)
    assert got == want == [("c01", 2), ("d02", 2)]
    assert restored.totals.discount == fresh.totals.discount == 12
    assert restored.totals.total == fresh.totals.total == 100
    assert restored.warnings == []


def test_broken_combo_restores_missing_first_item_and_keeps_other_lines() -> None:
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="add_item", item_id="d01", qty=1),
            CartAction(type="remove_item", item_id="c01"),
        ]
    )
    assert step.totals.discount == 0
    restored = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="set_qty", combo_id="cb1", qty=1)],
    )
    got = sorted((line.item_id, line.qty) for line in restored.cart)
    assert got == [("c01", 1), ("d01", 1), ("d02", 1)]
    assert restored.totals.discount == 6
    assert restored.totals.total == 68
    assert restored.warnings == []


def test_underfilled_combo_item_is_topped_up_by_set_qty() -> None:
    """四人分享的蛋挞从 4 被单独改成 2，套餐拆散；改回 1 套要补足 4 个并恢复折扣。"""
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb4"),
            CartAction(type="set_qty", item_id="t01", qty=2),
        ]
    )
    assert step.totals.discount == 0
    assert any("拆开" in w.message for w in step.warnings)
    restored = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="set_qty", combo_id="cb4", qty=1)],
    )
    fresh = run(actions=[CartAction(type="add_combo", combo_id="cb4")])
    got = sorted((line.item_id, line.qty) for line in restored.cart)
    want = sorted((line.item_id, line.qty) for line in fresh.cart)
    assert got == want == [("d02", 2), ("t01", 4), ("w01", 1)]
    assert restored.totals.discount == fresh.totals.discount == 26
    assert restored.totals.total == fresh.totals.total == 226
    assert restored.warnings == []


def test_set_qty_by_combo_trims_extra_item_qty_to_target() -> None:
    """套餐某行被单独加大过，改量按套数归位，多出来的份数减掉。"""
    result = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="set_qty", item_id="c01", qty=5),
            CartAction(type="set_qty", combo_id="cb1", qty=2),
        ]
    )
    got = sorted((line.item_id, line.qty) for line in result.cart)
    assert got == [("c01", 2), ("d02", 2)]
    assert result.totals.discount == 12


# ---------- 套餐拆散后再来一份：旧散行并入同一套比例 ----------


def test_add_combo_absorbs_broken_leftover_into_ratio() -> None:
    """删掉拿铁后只剩提拉米苏，说「再来一份」要把旧行一并归位成两套，折扣恢复。"""
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="remove_item", item_id="d02"),
        ]
    )
    assert step.totals.discount == 0
    added = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="add_combo", combo_id="cb1")],
    )
    fresh = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="add_combo", combo_id="cb1"),
        ]
    )
    got = sorted((line.item_id, line.qty) for line in added.cart)
    want = sorted((line.item_id, line.qty) for line in fresh.cart)
    assert got == want == [("c01", 2), ("d02", 2)]
    assert added.totals.discount == fresh.totals.discount == 12
    assert added.totals.total == fresh.totals.total == 100
    assert added.warnings == [] and added.rejected == []
    fresh_rows = {line.item_id: line for line in fresh.cart}
    for line in added.cart:
        assert line.key == fresh_rows[line.item_id].key
        assert line.spec == fresh_rows[line.item_id].spec


def test_add_combo_absorbs_underfilled_combo_into_ratio() -> None:
    """四人分享的蛋挞被单独改成 2，说「再来一份」要补成两整套：2/4/8。"""
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb4"),
            CartAction(type="set_qty", item_id="t01", qty=2),
        ]
    )
    assert step.totals.discount == 0
    added = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="add_combo", combo_id="cb4")],
    )
    fresh = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb4"),
            CartAction(type="add_combo", combo_id="cb4"),
        ]
    )
    got = sorted((line.item_id, line.qty) for line in added.cart)
    want = sorted((line.item_id, line.qty) for line in fresh.cart)
    assert got == want == [("d02", 4), ("t01", 8), ("w01", 2)]
    assert added.totals.discount == fresh.totals.discount == 51
    assert added.totals.total == fresh.totals.total == 453
    assert added.warnings == [] and added.rejected == []


def test_add_combo_absorbs_excess_and_keeps_other_lines() -> None:
    """套餐某行被单独加大、还夹着单点行：再来一份只归位该套餐，单点行不动。"""
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="add_item", item_id="d01", qty=1),
            CartAction(type="set_qty", item_id="c01", qty=5),
        ]
    )
    added = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="add_combo", combo_id="cb1")],
    )
    got = sorted((line.item_id, line.qty, line.combo_id) for line in added.cart)
    assert got == [("c01", 2, "cb1"), ("d01", 1, None), ("d02", 2, "cb1")]
    assert added.totals.discount == 12
    assert added.totals.total == 118
    assert added.warnings == [] and added.rejected == []


def test_add_combo_on_broken_combo_restores_missing_first_item() -> None:
    """删掉展开的第一样后再说再来一份，也要补回第一样并凑成两套。"""
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb1"),
            CartAction(type="remove_item", item_id="c01"),
        ]
    )
    added = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="add_combo", combo_id="cb1")],
    )
    assert sorted((line.item_id, line.qty) for line in added.cart) == [("c01", 2), ("d02", 2)]
    assert all(line.combo_id == "cb1" for line in added.cart)
    assert added.totals.discount == 12
    assert added.warnings == [] and added.rejected == []


def test_add_combo_on_broken_combo_over_limit_rejects_without_changes() -> None:
    """归位后的目标份数超单行上限时整条拒绝，旧散行原样不动。"""
    step = run(
        actions=[
            CartAction(type="add_combo", combo_id="cb4"),
            CartAction(type="set_qty", combo_id="cb4", qty=24),
            CartAction(type="set_qty", item_id="w01", qty=30),
        ]
    )
    added = run(
        cart=_rows_of(step.cart),
        actions=[CartAction(type="add_combo", combo_id="cb4")],
    )
    got = sorted((line.item_id, line.qty) for line in added.cart)
    assert got == [("d02", 48), ("t01", 96), ("w01", 30)]
    assert [issue.type for issue in added.rejected] == ["add_combo"]
    assert "单行数量不能超过" in added.rejected[0].message
    assert added.totals.total == step.totals.total
    assert added.totals.discount == step.totals.discount


# ---------- set_spec / remove_addon 按 combo_id 定位到套餐里的那一行 ----------


def test_set_spec_by_combo_id_targets_only_combo_row() -> None:
    """同样一份拿铁，单点一行、套餐里一行：带 combo_id 只改套餐那一行，单点不动。"""
    base = run(actions=[
        CartAction(type="add_item", item_id="d02", qty=1),
        CartAction(type="add_combo", combo_id="cb1"),
    ])
    result = run(cart=_rows_of(base.cart), actions=[
        CartAction(type="set_spec", item_id="d02", combo_id="cb1", spec={"temp": ["冰"]}),
    ])
    standalone = next(line for line in result.cart if line.item_id == "d02" and line.combo_id is None)
    combo_row = next(line for line in result.cart if line.item_id == "d02" and line.combo_id == "cb1")
    assert standalone.spec["temp"] == ["热"]
    assert combo_row.spec["temp"] == ["冰"]
    assert result.totals.discount == 6
    assert result.rejected == []


def test_set_spec_by_combo_id_only_lands_on_unique_supporting_row() -> None:
    """只给 combo_id：单人下午茶里只有拿铁有温度，换成冰的落它，提拉米苏不动。"""
    base = run(actions=[CartAction(type="add_combo", combo_id="cb1")])
    result = run(cart=_rows_of(base.cart), actions=[
        CartAction(type="set_spec", combo_id="cb1", spec={"temp": ["冰"]}),
    ])
    combo = {line.item_id: line for line in result.cart}
    assert combo["d02"].spec["temp"] == ["冰"]
    assert combo["c01"].spec["sweet"] == ["标准"]
    assert result.rejected == []


def test_set_spec_by_combo_id_only_asks_when_two_rows_support_it() -> None:
    """甜度两样都能改，只给套餐不点哪一样要反问，不能把整套都改了。"""
    base = run(actions=[CartAction(type="add_combo", combo_id="cb1")])
    result = run(cart=_rows_of(base.cart), actions=[
        CartAction(type="set_spec", combo_id="cb1", spec={"sweet": ["少糖"]}),
    ])
    got = [(line.item_id, line.spec["sweet"]) for line in result.cart]
    assert got == [("c01", ["标准"]), ("d02", ["不另外加糖"])]
    assert [issue.type for issue in result.rejected] == ["set_spec"]
    assert "提拉米苏" in result.rejected[0].message and "拿铁" in result.rejected[0].message


def test_set_spec_with_wrong_combo_id_does_not_touch_standalone() -> None:
    """combo_id 对不上那一行时按找不到拒绝，不退回按 item_id 改单点的那行。"""
    base = run(actions=[CartAction(type="add_item", item_id="d02", qty=1)])
    result = run(cart=_rows_of(base.cart), actions=[
        CartAction(type="set_spec", item_id="d02", combo_id="cb1", spec={"temp": ["冰"]}),
    ])
    assert result.cart[0].spec["temp"] == ["热"]
    assert any("找不到" in issue.message for issue in result.rejected)


def test_remove_addon_by_combo_id_targets_only_combo_row() -> None:
    """单点的提拉米苏和套餐里的都加了可可粉：带 combo_id + item_id 只减套餐那一份。"""
    rows = [
        CartLineIn(item_id="c01", qty=1, spec={"sweet": ["标准"], "addon": ["奶油", "可可粉"]}),
        CartLineIn(item_id="c01", qty=1, combo_id="cb1", spec={"sweet": ["标准"], "addon": ["奶油", "可可粉"]}),
        CartLineIn(item_id="d02", qty=1, combo_id="cb1"),
    ]
    result = run(cart=rows, actions=[
        CartAction(type="remove_addon", combo_id="cb1", item_id="c01", addons=["可可粉"]),
    ])
    standalone = next(line for line in result.cart if line.combo_id is None)
    combo_row = next(line for line in result.cart if line.combo_id == "cb1" and line.item_id == "c01")
    assert standalone.spec["addon"] == ["奶油", "可可粉"]
    assert combo_row.spec["addon"] == ["奶油"]
    assert result.rejected == []


def test_remove_addon_by_combo_id_only_lands_on_unique_holder() -> None:
    rows = [
        CartLineIn(item_id="c01", qty=1, combo_id="cb1", spec={"sweet": ["标准"], "addon": ["奶油", "可可粉"]}),
        CartLineIn(item_id="d02", qty=1, combo_id="cb1"),
    ]
    result = run(cart=rows, actions=[
        CartAction(type="remove_addon", combo_id="cb1", addons=["可可粉"]),
    ])
    row = next(line for line in result.cart if line.item_id == "c01")
    assert row.spec["addon"] == ["奶油"]
    assert result.rejected == []


def test_remove_addon_by_combo_id_only_asks_when_two_rows_hold_it() -> None:
    """双人下午茶里的草莓千层和抹茶卷都带奶油：只给套餐就问哪一份。"""
    rows = [
        CartLineIn(item_id="c02", qty=1, combo_id="cb2", spec={"addon": ["奶油"]}),
        CartLineIn(item_id="c03", qty=1, combo_id="cb2", spec={"addon": ["奶油"]}),
        CartLineIn(item_id="d02", qty=1, combo_id="cb2"),
    ]
    result = run(cart=rows, actions=[
        CartAction(type="remove_addon", combo_id="cb2", addons=["奶油"]),
    ])
    assert [line.spec.get("addon") for line in result.cart[:2]] == [["奶油"], ["奶油"]]
    assert [issue.type for issue in result.rejected] == ["remove_addon"]
    assert "草莓千层" in result.rejected[0].message and "抹茶卷" in result.rejected[0].message


def test_remove_item_with_combo_and_item_id_removes_only_that_row() -> None:
    """combo_id 和 item_id 一起给是定位套餐里那一行，只删拿铁，不是删整套。"""
    base = run(actions=[CartAction(type="add_combo", combo_id="cb1")])
    result = run(cart=_rows_of(base.cart), actions=[
        CartAction(type="remove_item", combo_id="cb1", item_id="d02"),
    ])
    assert [line.item_id for line in result.cart] == ["c01"]
    assert result.totals.discount == 0
    assert result.rejected == []


def test_set_qty_with_combo_and_item_id_sets_that_row_only() -> None:
    """同理，带 item_id 的 set_qty 是改套餐里那一行的数量，不是按套数改整套。"""
    base = run(actions=[CartAction(type="add_combo", combo_id="cb1")])
    result = run(cart=_rows_of(base.cart), actions=[
        CartAction(type="set_qty", combo_id="cb1", item_id="d02", qty=2),
    ])
    assert {line.item_id: line.qty for line in result.cart} == {"c01": 1, "d02": 2}
    # 还是凑得出 1 套完整套餐，只按 1 套优惠，多出的那份拿铁按原价
    assert result.totals.discount == 6
    assert result.rejected == []
