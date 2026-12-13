"""改规格动作的测试。

这一条动作是补能力缺口加的：顾客说「换成冰的」「改大杯」「加点可可粉」，
早先协议里没有对应动作，模型只能用 set_qty 传原来的数量硬凑，
规格没动、话术还说成「改成 1 杯」。这里锁住三条性质：
只改说到的那一项、加料是累加、改完价格和指纹跟着变。
"""

from app.ai import fallback
from app.schemas import CartAction, CartLineIn, CartRequest, Focus
from app.services.cart import execute


def run(rows=None, actions=None):
    return execute(
        CartRequest(
            cart=[CartLineIn(**row) for row in (rows or [])],
            actions=[CartAction(**action) for action in (actions or [])],
        )
    )


def latte(qty=1, **spec):
    return {"item_id": "d02", "qty": qty, "spec": spec} if spec else {"item_id": "d02", "qty": qty}


# ---------- 单选规格按键覆盖 ----------


def test_change_temp_keeps_other_specs() -> None:
    """换温度只该动温度。杯型、奶、糖度都是顾客选过的，不能顺手回默认。"""
    result = run([{"item_id": "d02", "qty": 1, "spec": {
        "temp": ["热"], "milk": ["燕麦奶"], "sweet": ["半糖"], "size": ["大杯"],
    }}], [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["冰"]}}])

    assert len(result.cart) == 1
    spec = result.cart[0].spec
    assert spec["temp"] == ["冰"]
    assert spec["milk"] == ["燕麦奶"]
    assert spec["sweet"] == ["半糖"]
    assert spec["size"] == ["大杯"]


def test_change_size_recomputes_price() -> None:
    """大杯多 4 元。改规格必须重算单价，不然顾客看到的价和结算价对不上。"""
    result = run([latte()], [{"type": "set_spec", "item_id": "d02", "spec": {"size": ["大杯"]}}])

    line = result.cart[0]
    assert line.spec["size"] == ["大杯"]
    assert line.unit_price == 28
    assert line.line_total == 28


def test_change_spec_keeps_qty() -> None:
    """改规格不该动数量。三杯一起换成冰的，还是三杯。"""
    result = run([{"item_id": "d02", "qty": 3, "spec": {"temp": ["热"]}}],
                 [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["冰"]}}])

    assert result.cart[0].qty == 3
    assert result.cart[0].line_total == 72


# ---------- 多选规格做并集 ----------


def test_addon_is_union_not_replace() -> None:
    """加料是累加的东西。已经加了奶油，再要可可粉，两样都要在。"""
    result = run([{"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": ["奶油"]}}],
                 [{"type": "set_spec", "item_id": "c01", "spec": {"addon": ["可可粉"]}}])

    addon = result.cart[0].spec["addon"]
    assert "奶油" in addon
    assert "可可粉" in addon
    # 32 基础 + 奶油 3 + 可可粉 2
    assert result.cart[0].unit_price == 37


def test_addon_respects_group_max() -> None:
    """加料组本身有上限，超出部分由校验层截掉，不静默多收钱。"""
    result = run([{"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": ["奶油"]}}],
                 [{"type": "set_spec", "item_id": "c01",
                   "spec": {"addon": ["可可粉", "坚果碎"]}}])

    assert len(result.cart[0].spec["addon"]) <= 2
    assert any("最多选" in note.message for note in result.warnings)


# ---------- 指纹与冲突 ----------


def test_key_changes_after_spec_change() -> None:
    """规格变了指纹就得变。指纹是购物车的行身份，不变的话下次按旧钥匙就找错行。"""
    before = run([latte()]).cart[0].key
    after = run([latte()], [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["冰"]}}]).cart[0].key

    assert before != after
    assert "temp:冰" in after


def test_collision_merges_qty() -> None:
    """改完撞上另一行同样的规格时并数量，不留两行一模一样的。"""
    result = run([
        {"item_id": "d02", "qty": 1, "spec": {"temp": ["热"]}},
        {"item_id": "d02", "qty": 2, "spec": {"temp": ["冰"]}},
    ], [{"type": "set_spec", "key": "d02|-|milk:全脂奶|size:中杯|sweet:不另外加糖|temp:热",
         "spec": {"temp": ["冰"]}}])

    assert len(result.cart) == 1
    assert result.cart[0].qty == 3
    assert result.cart[0].spec["temp"] == ["冰"]


# ---------- 不改的情况 ----------


def test_illegal_option_is_refused_with_note() -> None:
    """给了菜单里没有的选项，回退到原来的值并说明，不能悄悄当成改成功。"""
    result = run([latte()], [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["常温"]}}])

    assert result.cart[0].spec["temp"] == ["热"]
    assert any("常温" in note.message for note in result.warnings)
    assert any(note.type == "set_spec" for note in result.rejected)


def test_same_spec_is_not_a_change() -> None:
    """改成和现在一样，就当没发生，别把旧行删了换个等价的新行。"""
    result = run([latte()], [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["热"]}}])

    assert len(result.cart) == 1
    assert any("没有变化" in note.message for note in result.rejected)


def test_missing_line_is_refused() -> None:
    result = run([], [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["冰"]}}])

    assert result.cart == []
    assert any("找不到" in note.message for note in result.rejected)


def test_combo_member_keeps_combo_id() -> None:
    """套餐里的一样改规格，仍然算套餐里的，不能变成单点那行的价格。"""
    result = run([{"item_id": "d02", "qty": 1, "spec": {"temp": ["热"]}, "combo_id": "cb1"}],
                 [{"type": "set_spec", "item_id": "d02", "spec": {"temp": ["冰"]}}])

    assert result.cart[0].combo_id == "cb1"


# ---------- 兜底路径 ----------


def test_fallback_changes_temp_without_item_name() -> None:
    """断网时车只有一行，「换成冰的」靠单车定位，走改规格不是加一杯。"""
    cart = run([latte()]).cart
    actions, _ = fallback.parse("换成冰的", cart, None)

    assert [action["type"] for action in actions] == ["set_spec"]
    assert actions[0]["spec"] == {"temp": ["冰"]}


def test_fallback_adds_topping_not_cocoa_drink() -> None:
    """「加点可可粉」是给提拉米苏加料，不是加一杯热可可。别名「可可」抢过这一条。"""
    cart = run([{"item_id": "c01", "qty": 1}]).cart
    actions, _ = fallback.parse("加点可可粉", cart, None)

    assert actions and actions[0]["type"] == "set_spec"
    assert actions[0]["spec"] == {"addon": ["可可粉"]}


def test_fallback_qty_change_without_item_name_uses_focus() -> None:
    """连说两次改量，第二次句子里没有商品名，得靠焦点那行接住。"""
    cart = run([{"item_id": "c01", "qty": 2}]).cart
    focus = Focus(key=cart[0].key, item_id="c01", qty=2)
    actions, _ = fallback.parse("改成三份", cart, focus)

    assert actions == [{"type": "set_qty", "key": cart[0].key, "qty": 3}]


def test_fallback_does_not_treat_ordering_as_spec_change() -> None:
    """带数量的句子是加购。有「一杯」就说明要新点一份，不能当成改规格。"""
    cart = run([latte()]).cart
    actions, _ = fallback.parse("再来一杯拿铁", cart, None)

    assert actions and actions[0]["type"] == "add_item"
    assert actions[0]["qty"] == 1
