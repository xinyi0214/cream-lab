"""M1 接口与菜单服务测试。重点验证菜单数据自洽，坏数据不能悄悄放行。"""

from fastapi.testclient import TestClient

from app.main import app
from app.services import menu as menu_service
from app.services.menu import category_ids, default_spec, get_item, get_items, get_menu

client = TestClient(app)


# ---------- 接口 ----------


def test_menu_returns_ok() -> None:
    resp = client.get("/api/menu")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["currency"] == "CNY"


def test_menu_envelope_shape() -> None:
    body = client.get("/api/menu").json()
    assert set(body.keys()) == {"code", "data", "message"}
    assert set(body["data"].keys()) == {
        "version", "currency", "combo_discount", "categories", "items", "combos"
    }


def test_menu_has_categories_and_items() -> None:
    data = client.get("/api/menu").json()["data"]
    assert len(data["categories"]) >= 5
    assert len(data["items"]) >= 15


def test_menu_item_fields_complete() -> None:
    data = client.get("/api/menu").json()["data"]
    for item in data["items"]:
        for field in ("id", "cat", "name", "price", "unit", "desc", "tags", "specs"):
            assert field in item, f"{item.get('id')} 缺字段 {field}"
        assert item["price"] > 0
        assert item["name"]


def test_menu_item_carries_stock() -> None:
    """顾客菜单里每件商品都带库存：默认行 + 具体规格行，前端据此置灰。"""
    data = client.get("/api/menu").json()["data"]
    for item in data["items"]:
        stock = item["stock"]
        assert set(stock.keys()) == {"default", "specs"}, f"{item['id']} 库存字段形状不对"
        assert isinstance(stock["default"], int)
        assert isinstance(stock["specs"], dict)


def test_menu_item_carries_nutrition() -> None:
    """基础热量在 base_kcal，规格增减在 specs 的 kcal_delta，前端据此算一份热量。"""
    data = client.get("/api/menu").json()["data"]
    for item in data["items"]:
        assert isinstance(item.get("base_kcal"), (int, float)), f"{item['id']} 缺基础热量"
        for group in item.get("specs", []):
            for option in group.get("options", []):
                assert "kcal_delta" in option, f"{item['id']} 的 {group['key']} 选项缺热量增减"


# ---------- 数据自洽 ----------


def test_item_ids_unique() -> None:
    ids = [item.id for item in get_items()]
    assert len(ids) == len(set(ids))


def test_every_item_belongs_to_known_category() -> None:
    known = category_ids()
    for item in get_items():
        assert item.cat in known, f"{item.id} 的分类 {item.cat} 不在分类表里"


def test_single_group_has_valid_default() -> None:
    for item in get_items():
        for group in item.specs:
            if group.type != "single":
                continue
            labels = [opt.label for opt in group.options]
            assert labels, f"{item.id} 的规格组 {group.key} 没有选项"
            assert group.default in labels, f"{item.id} 的 {group.key} 默认值不在选项里"


def test_multi_group_has_limit_and_options() -> None:
    for item in get_items():
        for group in item.specs:
            if group.type != "multi":
                continue
            assert group.options, f"{item.id} 的多选组 {group.key} 没有选项"
            assert group.max is None or group.max >= 1


def test_whole_cake_requires_booking_tag() -> None:
    for item in get_items(cat="whole"):
        assert "需预订" in item.tags, f"{item.id} 是整模蛋糕，必须带需预订标签"


# ---------- 服务函数 ----------


def test_get_item_hit_and_miss() -> None:
    assert get_item("c01") is not None
    assert get_item("no-such-item") is None


def test_default_spec_fills_single_and_empties_multi() -> None:
    item = get_item("c01")
    assert item is not None
    spec = default_spec(item)
    assert spec["sweet"] == ["标准"]
    assert spec["addon"] == []


def test_get_items_filter_by_category() -> None:
    cakes = get_items(cat="cake")
    assert cakes
    assert all(item.cat == "cake" for item in cakes)


def test_menu_is_cached() -> None:
    assert get_menu() is get_menu()


def test_menu_service_exposes_raw_items() -> None:
    assert menu_service.get_menu().items
