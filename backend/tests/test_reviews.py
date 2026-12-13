"""评价体系的测试。

守四件事：只有真下过单才能评、一单里某样商品只能评一次、好评榜有门槛、
删评价要把图一起清掉。第四条最容易漏，图留在磁盘上没人管，越攒越多。
"""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.core.response import (
    CODE_ITEM_NOT_FOUND,
    CODE_OK,
    CODE_PARAM,
    CODE_REVIEW_INVALID,
    CODE_REVIEW_NOT_FOUND,
)
from app.main import app
from app.schemas import CartLine
from app.services import gallery
from app.services import menu as menu_service
from app.services import orders
from app.services import reviews as review_service

client = TestClient(app)

TOKEN = "test-token"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """订单库、上传目录、图片映射、菜单文件全挪到临时目录，别污染仓库里的 data/。

    菜单文件必须一起隔离。好评榜要测下架商品不上榜，下架走 menu_service.save，
    不隔离的话这个用例会把真实的 menu.json 改坏，后面所有用例跟着崩。
    """
    menu_service.reload()
    base_menu = menu_service.get_menu()

    monkeypatch.setattr(orders, "DB_PATH", tmp_path / "orders.db")
    monkeypatch.setattr(gallery, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(gallery, "REVIEW_DIR", tmp_path / "uploads" / "reviews")
    monkeypatch.setattr(gallery, "MAP_PATH", tmp_path / "images.json")
    monkeypatch.setattr(settings, "admin_token", TOKEN)
    monkeypatch.setattr(menu_service, "MENU_PATH", tmp_path / "menu.json")

    menu_service.save(base_menu)
    menu_service.reload()
    yield tmp_path
    menu_service.reload()


def _line(item_id, qty=1) -> CartLine:
    return CartLine(
        key=f"{item_id}|",
        item_id=item_id,
        name=f"商品{item_id}",
        unit="份",
        qty=qty,
        unit_price=30.0,
        line_total=30.0 * qty,
        spec={},
    )


def _order(*item_ids) -> str:
    return orders.create([_line(item_id) for item_id in item_ids], "自取").order_no


def _post(order_no, item_id, rating=5, content="") -> dict:
    return client.post(
        "/api/reviews",
        json={"order_no": order_no, "item_id": item_id, "rating": rating, "content": content},
    ).json()


def _admin(method, url, **kwargs):
    return client.request(method, url, headers={"X-Admin-Token": TOKEN}, **kwargs).json()


def _image(size=(40, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 120, 90)).save(buf, "PNG")
    return buf.getvalue()


# ---------- 写评价 ----------


def test_can_review_bought_item(sandbox) -> None:
    no = _order("c01")
    body = _post(no, "c01", rating=4, content="好吃")
    assert body["code"] == CODE_OK
    assert body["data"]["rating"] == 4
    assert body["data"]["content"] == "好吃"
    assert body["data"]["images"] == []


def test_unknown_order_is_rejected(sandbox) -> None:
    body = _post("CY209901010001", "c01")
    assert body["code"] == CODE_REVIEW_INVALID


def test_item_not_in_order_is_rejected(sandbox) -> None:
    """买的是 c01，不能跑去评 c02。"""
    no = _order("c01")
    body = _post(no, "c02")
    assert body["code"] == CODE_REVIEW_INVALID


def test_same_item_cannot_be_reviewed_twice(sandbox) -> None:
    no = _order("c01")
    assert _post(no, "c01")["code"] == CODE_OK
    assert _post(no, "c01")["code"] == CODE_REVIEW_INVALID


def test_one_order_can_review_several_items(sandbox) -> None:
    """一单买了两样，两样都能各评一次。"""
    no = _order("c01", "c02")
    assert _post(no, "c01")["code"] == CODE_OK
    assert _post(no, "c02")["code"] == CODE_OK


def test_rating_out_of_range_is_rejected(sandbox) -> None:
    no = _order("c01")
    assert client.post(
        "/api/reviews",
        json={"order_no": no, "item_id": "c01", "rating": 6, "content": ""},
    ).status_code == 422


def test_content_is_trimmed_to_200(sandbox) -> None:
    no = _order("c01")
    body = _post(no, "c01", content="好" * 300)
    assert len(body["data"]["content"]) == 200


def test_unknown_item_is_rejected(sandbox) -> None:
    no = _order("c01")
    assert _post(no, "zzz")["code"] == CODE_ITEM_NOT_FOUND


# ---------- 查评价 ----------


def test_list_and_average(sandbox) -> None:
    first = _order("c01")
    second = _order("c01")
    _post(first, "c01", rating=5)
    _post(second, "c01", rating=3)

    body = client.get("/api/reviews", params={"item_id": "c01"}).json()
    assert body["code"] == CODE_OK
    assert body["data"]["count"] == 2
    assert body["data"]["avg"] == 4.0
    # 新的在前
    assert body["data"]["rows"][0]["rating"] == 3


def test_empty_reviews_give_zero_average(sandbox) -> None:
    body = client.get("/api/reviews", params={"item_id": "c01"}).json()
    assert body["data"]["count"] == 0
    assert body["data"]["avg"] == 0.0


def test_newest_first(sandbox) -> None:
    first = _order("c01")
    second = _order("c01")
    _post(first, "c01", content="先")
    _post(second, "c01", content="后")

    rows = client.get("/api/reviews", params={"item_id": "c01"}).json()["data"]["rows"]
    assert [row["content"] for row in rows] == ["后", "先"]


# ---------- 评价图 ----------


def _upload(review_id, payload=None):
    return client.post(
        f"/api/reviews/{review_id}/image",
        files={"file": ("shot.png", payload or _image(), "image/png")},
    ).json()


def test_review_can_have_images(sandbox) -> None:
    no = _order("c01")
    review_id = _post(no, "c01")["data"]["id"]
    body = _upload(review_id)
    assert body["code"] == CODE_OK
    assert len(body["data"]["images"]) == 1
    assert body["data"]["images"][0].startswith("/uploads/reviews/")


def test_review_image_limit_is_three(sandbox) -> None:
    no = _order("c01")
    review_id = _post(no, "c01")["data"]["id"]
    for _ in range(3):
        assert _upload(review_id)["code"] == CODE_OK

    body = _upload(review_id)
    assert body["code"] == CODE_PARAM
    assert len(review_service.get(review_id).images) == 3
    # 第四张被拒之后不该在磁盘上留文件
    assert len(list((sandbox / "uploads" / "reviews").glob(f"r{review_id}-*.webp"))) == 3


def test_image_on_missing_review_is_rejected(sandbox) -> None:
    assert _upload(9999)["code"] == CODE_REVIEW_NOT_FOUND


# ---------- 管理员回复与删除 ----------


def test_admin_can_reply(sandbox) -> None:
    no = _order("c01")
    review_id = _post(no, "c01", content="有点甜")["data"]["id"]

    body = _admin("POST", f"/api/admin/reviews/{review_id}/reply", json={"reply": "下次少糖试试"})
    assert body["code"] == CODE_OK
    assert body["data"]["reply"] == "下次少糖试试"
    assert body["data"]["replied_at"]


def test_reply_can_be_cleared(sandbox) -> None:
    no = _order("c01")
    review_id = _post(no, "c01")["data"]["id"]
    _admin("POST", f"/api/admin/reviews/{review_id}/reply", json={"reply": "收到"})
    body = _admin("POST", f"/api/admin/reviews/{review_id}/reply", json={"reply": ""})
    assert body["data"]["reply"] == ""
    assert body["data"]["replied_at"] == ""


def test_delete_review_removes_images(sandbox) -> None:
    no = _order("c01")
    review_id = _post(no, "c01")["data"]["id"]
    _upload(review_id)
    _upload(review_id)

    files = list((sandbox / "uploads" / "reviews").glob(f"r{review_id}-*.webp"))
    assert len(files) == 2

    body = _admin("DELETE", f"/api/admin/reviews/{review_id}")
    assert body["code"] == CODE_OK
    assert review_service.get(review_id) is None
    assert not any(path.exists() for path in files)


def test_admin_review_list_filters_by_item(sandbox) -> None:
    no = _order("c01", "c02")
    _post(no, "c01")
    _post(no, "c02")

    body = _admin("GET", "/api/admin/reviews", params={"item_id": "c01"})
    assert body["code"] == CODE_OK
    assert len(body["data"]["rows"]) == 1
    assert body["data"]["rows"][0]["item_id"] == "c01"


def test_admin_reply_needs_token(sandbox) -> None:
    no = _order("c01")
    review_id = _post(no, "c01")["data"]["id"]
    body = client.post(
        f"/api/admin/reviews/{review_id}/reply", json={"reply": "x"}
    ).json()
    assert body["code"] != CODE_OK


# ---------- 好评榜 ----------


def _three_reviews(item_id, rating) -> None:
    for _ in range(review_service.MIN_RANK_COUNT):
        _post(_order(item_id), item_id, rating=rating)


def test_rating_ranking_needs_min_count(sandbox) -> None:
    """只评两条不上榜，第三条才进。"""
    _post(_order("c01"), "c01", rating=5)
    _post(_order("c01"), "c01", rating=5)
    body = client.get("/api/ranking/ratings").json()
    assert body["data"]["rows"] == []
    assert body["data"]["min_count"] == 3

    _post(_order("c01"), "c01", rating=5)
    body = client.get("/api/ranking/ratings").json()
    assert [row["item_id"] for row in body["data"]["rows"]] == ["c01"]


def test_rating_ranking_sorted_by_average(sandbox) -> None:
    _three_reviews("c01", 3)
    _three_reviews("c02", 5)
    body = client.get("/api/ranking/ratings").json()
    rows = body["data"]["rows"]
    assert [row["item_id"] for row in rows] == ["c02", "c01"]
    assert rows[0]["avg"] == 5.0
    assert rows[0]["count"] == 3


def test_rating_ranking_skips_inactive(sandbox) -> None:
    _three_reviews("c02", 5)
    menu = menu_service.get_menu()
    items = [i.model_copy(update={"active": False}) if i.id == "c02" else i for i in menu.items]
    menu_service.save(menu.model_copy(update={"items": items}))

    body = client.get("/api/ranking/ratings").json()
    assert "c02" not in [row["item_id"] for row in body["data"]["rows"]]
    menu_service.reload()
