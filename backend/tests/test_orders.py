"""订单存储测试。每个用例用临时库，不碰真实数据文件。"""

from datetime import datetime

import pytest

from app.schemas import CartLine
from app.services import orders


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "DB_PATH", tmp_path / "orders.db")


def line(item_id="c01", name="提拉米苏", unit="份", qty=1, unit_price=32.0, spec=None) -> CartLine:
    return CartLine(
        key=f"{item_id}|sweet:标准",
        item_id=item_id,
        name=name,
        unit=unit,
        qty=qty,
        unit_price=unit_price,
        line_total=round(unit_price * qty, 2),
        spec=spec if spec is not None else {"sweet": ["标准"]},
    )


def test_order_no_has_date_and_seq() -> None:
    order = orders.create([line()], dining="自取", now=datetime(2026, 12, 3, 10, 0, 0))
    assert order.order_no == "CY202612030001"


def test_order_no_increases_same_day() -> None:
    stamp = datetime(2026, 12, 3, 10, 0, 0)
    first = orders.create([line()], dining="自取", now=stamp)
    second = orders.create([line()], dining="自取", now=stamp)
    assert first.order_no == "CY202612030001"
    assert second.order_no == "CY202612030002"


def test_order_no_resets_next_day() -> None:
    first = orders.create([line()], dining="自取", now=datetime(2026, 12, 3, 23, 0, 0))
    second = orders.create([line()], dining="自取", now=datetime(2026, 12, 4, 0, 5, 0))
    assert first.order_no == "CY202612030001"
    assert second.order_no == "CY202612040001"


def test_empty_cart_is_rejected() -> None:
    with pytest.raises(orders.OrderError):
        orders.create([], dining="自取")


def test_totals_are_summed_from_lines() -> None:
    order = orders.create([line(qty=2), line(item_id="d01", name="冰美式", unit="杯", qty=3, unit_price=18.0)], dining="堂食")
    assert order.count == 5
    assert order.total == 32 * 2 + 18 * 3


def test_get_returns_full_snapshot() -> None:
    created = orders.create([line(qty=2)], dining="堂食", remark="多给一张纸巾")
    fetched = orders.get(created.order_no)
    assert fetched is not None
    assert fetched.remark == "多给一张纸巾"
    assert fetched.items[0].name == "提拉米苏"
    assert fetched.items[0].qty == 2
    assert fetched.items[0].spec["sweet"] == ["标准"]


def test_get_unknown_returns_none() -> None:
    assert orders.get("CY202612039999") is None


def test_price_is_snapshot_not_recomputed() -> None:
    """存的是下单时的价格。以后菜单涨价，旧订单不能跟着变。"""
    orders.create([line(unit_price=32.0)], dining="自取", now=datetime(2026, 12, 3, 9, 0, 0))
    later = orders.create([line(unit_price=40.0)], dining="自取", now=datetime(2026, 12, 3, 11, 0, 0))

    old = orders.get("CY202612030001")
    assert old is not None
    assert old.items[0].unit_price == 32.0
    assert old.total == 32.0
    assert later.items[0].unit_price == 40.0


def test_remark_and_dining_persist() -> None:
    order = orders.create([line()], dining="自取", remark="不要撒糖粉")
    again = orders.get(order.order_no)
    assert again.dining == "自取"
    assert again.remark == "不要撒糖粉"
