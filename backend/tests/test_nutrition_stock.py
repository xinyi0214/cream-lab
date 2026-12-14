"""热量计算与库存扣减的专项测试。

守三件事：热量按规格算对、扣减落在正确规格、事务不会扣了不建单。
"""

import json
from datetime import datetime
from pathlib import Path

import pytest

from app.schemas import MenuItem
from app.services import orders, pricing, stock

MENU_PATH = Path(__file__).resolve().parents[1] / "app" / "data" / "menu.json"


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "DB_PATH", tmp_path / "orders.db")


def _item() -> MenuItem:
    data = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    return MenuItem(**next(i for i in data["items"] if i["id"] == "d02"))


def test_kcal_is_base_plus_selected_options() -> None:
    item = _item()
    # d02 基础 150，大杯 +80，燕麦奶 +25，半糖 -35
    spec = {"temp": ["冰"], "milk": ["燕麦奶"], "sweet": ["半糖"], "size": ["大杯"]}
    assert pricing.item_kcal(item, spec) == 150 + 80 + 25 - 35


def test_kcal_ignores_unknown_labels() -> None:
    item = _item()
    spec = {"milk": ["不存在的奶"]}
    assert pricing.item_kcal(item, spec) == item.base_kcal


def test_stock_key_matches_cart_spec_fingerprint() -> None:
    a = {"sweet": ["标准", "少糖"], "size": ["大杯"]}
    b = {"size": ["大杯"], "sweet": ["少糖", "标准"]}
    assert stock.spec_fingerprint(a) == stock.spec_fingerprint(b)


def test_deduct_falls_back_to_default_row() -> None:
    from app.schemas import CartLine

    line = CartLine(
        key="c01|-|sweet:少糖", item_id="c01", name="提拉米苏", unit="份",
        qty=2, unit_price=32, line_total=64, spec={"sweet": ["少糖"]},
    )
    conn = orders._connect()
    with conn:
        stock.deduct(conn, [line])
    # 没有少糖的专属库存行，扣的是默认行
    assert stock.get("c01", "") == 6
    assert stock.get("c01", "sweet:少糖") is None


def test_specific_spec_row_takes_priority() -> None:
    from app.schemas import CartLine

    stock.set_qty("c01", "sweet:少糖", 3)
    line = CartLine(
        key="c01|-|sweet:少糖", item_id="c01", name="提拉米苏", unit="份",
        qty=2, unit_price=32, line_total=64, spec={"sweet": ["少糖"]},
    )
    conn = orders._connect()
    with conn:
        stock.deduct(conn, [line])
    assert stock.get("c01", "sweet:少糖") == 1
    # 默认行没动
    assert stock.get("c01", "") == 8


def test_deduct_rejects_when_not_enough() -> None:
    from app.schemas import CartLine

    line = CartLine(
        key="c01|-|sweet:标准", item_id="c01", name="提拉米苏", unit="份",
        qty=99, unit_price=32, line_total=3168, spec={"sweet": ["标准"]},
    )
    conn = orders._connect()
    with pytest.raises(stock.StockError):
        with conn:
            stock.deduct(conn, [line])
    # 事务回滚，库存没少
    assert stock.get("c01", "") == 8


def test_order_creation_deducts_stock() -> None:
    from app.schemas import CartLine

    line = CartLine(
        key="c01|-|sweet:标准", item_id="c01", name="提拉米苏", unit="份",
        qty=3, unit_price=32, line_total=96, spec={"sweet": ["标准"]},
    )
    order = orders.create([line], "自取", now=datetime(2026, 12, 11, 10, 0, 0))
    assert order.order_no.endswith("0001")
    assert stock.get("c01", "") == 5


def test_failed_order_does_not_deduct() -> None:
    """库存不足时订单没建成，库存也不该少。"""
    from app.schemas import CartLine

    line = CartLine(
        key="c01|-|sweet:标准", item_id="c01", name="提拉米苏", unit="份",
        qty=99, unit_price=32, line_total=3168, spec={"sweet": ["标准"]},
    )
    with pytest.raises(stock.StockError):
        orders.create([line], "自取")
    assert stock.get("c01", "") == 8
    assert orders.get("CY202612110001") is None


def test_stock_connect_creates_missing_data_dir(tmp_path, monkeypatch) -> None:
    """data 目录不存在时读库存不能 500。

    新克隆的仓库里 backend/data 是空的，orders.db 被 gitignore，目录根本不进库。
    菜单接口一进来先读库存，stock 少一句建目录就整张菜单报 500，
    本机因为跑过一次订单目录已存在，一直没露出来。CI 在干净检出上跑才暴露。
    """
    from fastapi.testclient import TestClient

    from app.main import app

    # 指向一个父目录都不存在的路径，复现干净检出
    nested = tmp_path / "data" / "orders.db"
    assert not nested.parent.exists()
    monkeypatch.setattr(orders, "DB_PATH", nested)

    resp = TestClient(app).get("/api/menu")
    assert resp.status_code == 200
    assert nested.parent.is_dir()


def test_stock_connect_creates_missing_data_dir(tmp_path, monkeypatch) -> None:
    """data 目录不存在时读库存不能 500。

    新克隆的仓库里 backend/data 是空的，orders.db 被 gitignore，目录根本不进库。
    菜单接口一进来先读库存，stock 少一句建目录就整张菜单报 500，
    本机因为跑过一次订单目录已存在，一直没露出来。CI 在干净检出上跑才暴露。
    """
    from fastapi.testclient import TestClient

    from app.main import app

    # 指向一个父目录都不存在的路径，复现干净检出
    nested = tmp_path / "data" / "orders.db"
    assert not nested.parent.exists()
    monkeypatch.setattr(orders, "DB_PATH", nested)

    resp = TestClient(app).get("/api/menu")
    assert resp.status_code == 200
    assert nested.parent.is_dir()
