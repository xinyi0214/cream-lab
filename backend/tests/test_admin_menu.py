"""管理员上架、下架、改库存的测试。

菜单文件在临时目录里读写，不碰仓库里的真的 menu.json。
每一种写操作都守两件事：口令要验，写完之后顾客端要能立刻读到新状态。
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.response import CODE_ADMIN_AUTH, CODE_COMBO_BROKEN, CODE_ITEM_NOT_FOUND, CODE_OK
from app.main import app
from app.services import menu as menu_service

client = TestClient(app)
TOKEN = "test-token"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """把菜单挪到临时文件，每次用例都从仓库当前菜单复制一份。"""
    from app.services import menu as svc

    source = svc.MENU_PATH.read_bytes()
    target = tmp_path / "menu.json"
    target.write_bytes(source)
    monkeypatch.setattr(svc, "MENU_PATH", target)
    monkeypatch.setattr(settings, "admin_token", TOKEN)
    menu_service.reload()
    yield target
    menu_service.reload()


def _headers(token=TOKEN):
    return {"X-Admin-Token": token} if token else {}


def _item_payload(name="新品蛋糕"):
    return {
        "cat": "cake", "name": name, "name_en": "New Cake", "price": 28,
        "unit": "份", "base_kcal": 300, "stock": 7,
        "specs": [{"key": "sweet", "label": "甜度", "type": "single",
                   "default": "标准", "options": [
                       {"label": "标准", "delta": 0, "kcal_delta": 0},
                       {"label": "少糖", "delta": 0, "kcal_delta": -50}]}],
        "allergens": ["乳制品"],
    }


def test_admin_menu_requires_token(sandbox) -> None:
    assert client.get("/api/admin/menu", headers=_headers("wrong")).json()["code"] == CODE_ADMIN_AUTH


def test_add_item_persists_and_visible_to_customer(sandbox) -> None:
    body = client.post("/api/admin/item", json=_item_payload(), headers=_headers()).json()
    assert body["code"] == CODE_OK
    item_id = body["data"]["id"]
    assert any(i["id"] == item_id for i in client.get("/api/menu").json()["data"]["items"])
    saved = json.loads(sandbox.read_text(encoding="utf-8"))
    assert any(i["id"] == item_id for i in saved["items"])


def test_add_item_rejects_unknown_cat(sandbox) -> None:
    payload = _item_payload()
    payload["cat"] = "不存在"
    assert client.post("/api/admin/item", json=payload, headers=_headers()).json()["code"] != CODE_OK


def test_edit_item_keeps_image(sandbox, tmp_path, monkeypatch) -> None:
    from app.services import gallery
    from app.services import menu as svc

    # 图片由 gallery 映射覆盖进菜单，编辑商品不能把它抹掉
    map_path = tmp_path / "images.json"
    map_path.write_text(json.dumps({"c01": "/uploads/c01-test.webp"}), encoding="utf-8")
    monkeypatch.setattr(gallery, "MAP_PATH", map_path)
    menu_service.reload()

    payload = _item_payload("改过的提拉米苏")
    client.put("/api/admin/item/c01", json=payload, headers=_headers())
    item = svc.get_item("c01")
    assert item is not None
    assert item.image == "/uploads/c01-test.webp"
    assert item.name == "改过的提拉米苏"


def test_deactivate_item_hides_from_customer_and_combo(sandbox) -> None:
    body = client.put("/api/admin/item/d01/active", json={"active": False}, headers=_headers()).json()
    assert body["code"] == CODE_OK
    customer = client.get("/api/menu").json()["data"]
    assert not any(i["id"] == "d01" for i in customer["items"])
    # d01 在某个套餐里，套餐应被连带下架，避免顾客点到凑不齐的套餐
    assert not any(c["id"] == "cb1" for c in customer["combos"] if any(p["item_id"] == "d01" for p in c["items"]))


def test_stock_update_and_readback(sandbox) -> None:
    body = client.put("/api/admin/stock/c01", json={"qty": 3}, headers=_headers()).json()
    assert body["code"] == CODE_OK
    rows = client.get("/api/admin/stock", headers=_headers()).json()["data"]["rows"]
    row = next(r for r in rows if r["item_id"] == "c01" and r["spec_key"] == "")
    assert row["qty"] == 3


def test_stock_rejects_negative(sandbox) -> None:
    resp = client.put("/api/admin/stock/c01", json={"qty": -1}, headers=_headers())
    # Pydantic 在进 handler 前就拦下，返回 422；不进 handler 也说明没写进去
    assert resp.status_code in (422, 200)
    if resp.status_code == 200:
        assert resp.json()["code"] != CODE_OK


def test_stock_rejects_combo(sandbox) -> None:
    body = client.put("/api/admin/stock/cb1", json={"qty": 5}, headers=_headers()).json()
    assert body["code"] != CODE_OK


def test_add_combo_checks_members(sandbox) -> None:
    payload = {"name": "新套餐", "items": [{"item_id": "c01", "qty": 1}, {"item_id": "不存在", "qty": 1}]}
    body = client.post("/api/admin/combo", json=payload, headers=_headers()).json()
    assert body["code"] == CODE_COMBO_BROKEN


def test_add_combo_persists(sandbox) -> None:
    payload = {"name": "新套餐", "items": [{"item_id": "c01", "qty": 1}]}
    body = client.post("/api/admin/combo", json=payload, headers=_headers()).json()
    assert body["code"] == CODE_OK
    assert any(c["id"] == body["data"]["id"] for c in client.get("/api/menu").json()["data"]["combos"])


def test_deactivate_combo_hides_from_customer(sandbox) -> None:
    combo_id = client.get("/api/menu").json()["data"]["combos"][0]["id"]
    body = client.put(f"/api/admin/combo/{combo_id}/active", json={"active": False}, headers=_headers()).json()
    assert body["code"] == CODE_OK
    assert not any(c["id"] == combo_id for c in client.get("/api/menu").json()["data"]["combos"])
