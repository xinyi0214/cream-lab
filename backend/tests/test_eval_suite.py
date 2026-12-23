"""评测 runner 的入参转换测试。打桩模型不涉及，只验第二轮请求带没带全字段。"""

from app.schemas import CartLine
from scripts.eval_suite import _cart_rows

KEY = "c01|cb1|addon:|sweet:标准"


def test_cart_rows_keeps_combo_id() -> None:
    """漏掉 combo_id，第二轮购物车会被当成散点：折扣没了，「再来一份」也认不出整套。"""
    line = CartLine(
        key=KEY, item_id="c01", name="提拉米苏", unit="份", qty=1,
        unit_price=32, line_total=32, spec={"sweet": ["标准"], "addon": []}, combo_id="cb1",
    )
    rows = _cart_rows([line])
    assert rows[0].combo_id == "cb1"
    assert rows[0].spec == {"sweet": ["标准"], "addon": []}


def test_cart_rows_without_combo_stays_none() -> None:
    line = CartLine(
        key="c01|-|addon:|sweet:标准", item_id="c01", name="提拉米苏", unit="份", qty=1,
        unit_price=32, line_total=32, spec={"sweet": ["标准"], "addon": []},
    )
    assert _cart_rows([line])[0].combo_id is None
