"""下单接口测试。走 HTTP 层，验证结账比加购严在哪。"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import orders, stock

client = TestClient(app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "DB_PATH", tmp_path / "orders.db")


def place(body):
    return client.post("/api/order", json=body)


def test_empty_cart_cannot_checkout() -> None:
    data = place({"cart": [], "dining": "自取"}).json()
    assert data["code"] == 3001
    assert "空" in data["message"]


def test_place_order_returns_number_and_totals() -> None:
    data = place(
        {
            "cart": [{"item_id": "c01", "qty": 2, "spec": {"sweet": ["标准"], "addon": []}}],
            "dining": "自取",
            "remark": "  不要撒糖粉  ",
        }
    ).json()
    assert data["code"] == 0
    order = data["data"]
    assert order["order_no"].startswith("CY")
    assert order["count"] == 2
    assert order["total"] == 64
    assert order["remark"] == "不要撒糖粉"
    assert order["eta_minutes"] == 6
    assert order["items"][0]["name"] == "提拉米苏"


def test_price_comes_from_menu_not_client() -> None:
    """客户端连价格字段都没有，单价只能来自菜单。这是价格唯一真相源的下游保证。"""
    data = place(
        {
            "cart": [{"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}, "unit_price": 0.01}],
            "dining": "堂食",
        }
    ).json()
    assert data["data"]["total"] == 32


def test_unknown_item_blocks_checkout() -> None:
    """加购会丢脏行继续，结账不许。少一行顾客看不出来，钱就算错了。"""
    data = place(
        {
            "cart": [
                {"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}},
                {"item_id": "龙虾堡", "qty": 1, "spec": {}},
            ],
            "dining": "自取",
        }
    ).json()
    assert data["code"] == 1001
    assert "不供应" in data["message"]


def test_order_is_persisted() -> None:
    data = place({"cart": [{"item_id": "t01", "qty": 3, "spec": {}}], "dining": "自取"}).json()
    order_no = data["data"]["order_no"]
    saved = orders.get(order_no)
    assert saved is not None
    assert saved.count == 3
    assert saved.items[0].name == "葡式蛋挞"


def test_eta_grows_with_count() -> None:
    # 这条只测出餐时长，库存种子 12 不够 20 份，先单独调高，不让库存挡住本用例
    stock.set_qty("t01", "", 50)
    many = place({"cart": [{"item_id": "t01", "qty": 20, "spec": {}}], "dining": "自取"}).json()
    assert many["data"]["eta_minutes"] == 40
