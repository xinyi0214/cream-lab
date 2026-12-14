"""购买榜统计的测试。守三件事：按订单行数算、套餐成员计入、下架商品不上榜。"""

import json
from datetime import datetime
from pathlib import Path

import pytest

from app.schemas import CartLine
from app.services import menu as menu_service
from app.services import orders

MENU_PATH = Path(__file__).resolve().parents[1] / "app" / "data" / "menu.json"


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "DB_PATH", tmp_path / "orders.db")


def _line(item_id, qty=1, combo_id=None):
    data = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    item = next(i for i in data["items"] if i["id"] == item_id)
    return CartLine(
        key=f"{item_id}|{combo_id or '-'}|", item_id=item_id, name=item["name"],
        unit=item["unit"], qty=qty, unit_price=item["price"], line_total=item["price"] * qty,
        spec={}, combo_id=combo_id,
    )


def test_counts_by_order_line_not_qty() -> None:
    """同一订单买 3 份算 1 次，不同订单各算 1 次。"""
    orders.create([_line("c01", qty=3)], "自取", now=datetime(2026, 12, 11, 10, 0, 0))
    orders.create([_line("c01", qty=1)], "自取", now=datetime(2026, 12, 11, 10, 0, 1))
    counts = orders.purchase_counts()
    assert counts["c01"] == 2


def test_combo_member_counts_as_line() -> None:
    """套餐展开后的成员商品按普通行计入购买次数。"""
    orders.create([_line("c01", qty=1, combo_id="cb1")], "自取", now=datetime(2026, 12, 11, 10, 0, 2))
    counts = orders.purchase_counts()
    assert counts["c01"] == 1


def test_ranking_only_active_items(sandbox) -> None:
    """下架商品不上榜。"""
    # 先建两单，一个商品在架，一个下架
    orders.create([_line("c01")], "自取", now=datetime(2026, 12, 11, 10, 0, 3))
    orders.create([_line("c02")], "自取", now=datetime(2026, 12, 11, 10, 0, 4))

    from fastapi.testclient import TestClient

    from app.main import app
    client = TestClient(app)

    # c02 下架
    menu = menu_service.get_menu()
    items = [i.model_copy(update={"active": False}) if i.id == "c02" else i for i in menu.items]
    menu_service.save(menu.model_copy(update={"items": items}))

    resp = client.get("/api/ranking/purchases").json()
    ids = [row["item_id"] for row in resp["data"]["rows"]]
    assert "c01" in ids
    assert "c02" not in ids


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """把菜单写回挪到临时文件，测完恢复，别污染仓库菜单。"""
    monkeypatch.setattr(menu_service, "MENU_PATH", tmp_path / "menu.json")
    menu_service.save(menu_service.get_menu())
    yield tmp_path
    menu_service.reload()
