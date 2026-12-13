"""管理员换图接口的测试。

这里守的是三件事：口令不对不能传、不是图片不能传、换完图菜单要立刻能读到新图。
第三条最容易漏，菜单有进程内缓存，忘了清缓存顾客那边就还是旧图。
"""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.core.response import (
    CODE_ADMIN_AUTH,
    CODE_ADMIN_DISABLED,
    CODE_ITEM_NOT_FOUND,
    CODE_OK,
    CODE_PARAM,
    CODE_UPLOAD_INVALID,
)
from app.main import app
from app.services import gallery
from app.services import menu as menu_service

client = TestClient(app)

TOKEN = "test-token"


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """把图与映射挪到临时目录，别污染仓库里的 data/。"""
    monkeypatch.setattr(gallery, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(gallery, "MAP_PATH", tmp_path / "images.json")
    monkeypatch.setattr(settings, "admin_token", TOKEN)
    menu_service.reload()
    yield tmp_path
    menu_service.reload()


def _image(fmt="PNG", size=(60, 60)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (190, 70, 70)).save(buf, fmt)
    return buf.getvalue()


def _post(item_id="c01", payload=None, token=TOKEN):
    return client.post(
        f"/api/admin/image/{item_id}",
        files={"file": ("a.png", payload if payload is not None else _image(), "image/png")},
        headers={"X-Admin-Token": token} if token else {},
    )


def test_disabled_when_token_not_configured(sandbox, monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_token", "")
    body = client.get("/api/admin/status", headers={"X-Admin-Token": "any"}).json()
    assert body["code"] == CODE_ADMIN_DISABLED


def test_wrong_token_is_rejected(sandbox) -> None:
    body = client.get("/api/admin/status", headers={"X-Admin-Token": "nope"}).json()
    assert body["code"] == CODE_ADMIN_AUTH


def test_missing_token_is_rejected(sandbox) -> None:
    body = client.get("/api/admin/status").json()
    assert body["code"] == CODE_ADMIN_AUTH


def test_right_token_passes(sandbox) -> None:
    body = client.get("/api/admin/status", headers={"X-Admin-Token": TOKEN}).json()
    assert body["code"] == CODE_OK
    assert body["data"]["uploaded"] == 0


def test_upload_writes_map_and_image_file(sandbox) -> None:
    body = _post().json()
    assert body["code"] == CODE_OK
    assert body["data"]["image"].startswith("/uploads/")

    stored = sandbox / "uploads" / body["data"]["image"].rsplit("/", 1)[-1]
    assert stored.exists()
    assert stored.suffix == ".webp"


def test_menu_sees_new_image_right_away(sandbox) -> None:
    """菜单是内存缓存的，换完图不清缓存顾客那边就还是旧图。"""
    assert menu_service.get_item("c01").image is None

    _post()

    assert menu_service.get_item("c01").image is not None


def test_large_image_is_shrunk(sandbox) -> None:
    body = _post(payload=_image(size=(2400, 1600))).json()
    assert body["code"] == CODE_OK

    stored = sandbox / "uploads" / body["data"]["image"].rsplit("/", 1)[-1]
    with Image.open(stored) as picture:
        assert max(picture.size) <= settings.upload_max_side


def test_not_an_image_is_rejected(sandbox) -> None:
    body = _post(payload="这不是图片，只是一串字节".encode("utf-8")).json()
    assert body["code"] == CODE_UPLOAD_INVALID


def test_unknown_item_is_rejected(sandbox) -> None:
    body = _post(item_id="zzz").json()
    assert body["code"] == CODE_ITEM_NOT_FOUND


def test_combo_can_have_own_image(sandbox) -> None:
    """套餐有自己的主图，换它不会连带换掉成员商品图。"""
    body = _post(item_id="cb1").json()
    assert body["code"] == CODE_OK
    assert body["data"]["image"].startswith("/uploads/")

    combo = menu_service.get_combo("cb1")
    assert combo is not None
    assert combo.image == body["data"]["image"]
    assert menu_service.get_item("c01").image is None


def test_combo_image_can_be_reset(sandbox) -> None:
    """套餐传错图也能退回占位图。"""
    _post(item_id="cb1")
    assert menu_service.get_combo("cb1").image is not None

    body = client.delete("/api/admin/image/cb1", headers={"X-Admin-Token": TOKEN}).json()
    assert body["code"] == CODE_OK
    assert menu_service.get_combo("cb1").image is None


def test_upload_appends_instead_of_replacing(sandbox) -> None:
    """多图之后上传是追加，第二张不会顶掉第一张。"""
    first = _post().json()["data"]["image"].rsplit("/", 1)[-1]
    second = _post().json()["data"]["image"].rsplit("/", 1)[-1]

    assert first != second
    assert (sandbox / "uploads" / first).exists()
    assert (sandbox / "uploads" / second).exists()
    assert len(gallery.images_of("c01")) == 2


def test_image_limit_is_five(sandbox) -> None:
    """第六张被拦下，而且不留下孤儿文件。"""
    for _ in range(5):
        assert _post().json()["code"] == CODE_OK

    body = _post().json()
    assert body["code"] == CODE_UPLOAD_INVALID
    assert len(gallery.images_of("c01")) == 5
    # 上传目录里只该有这五张，超限那张已经清掉
    assert len(list((sandbox / "uploads").glob("c01-*.webp"))) == 5


def test_remove_single_image_keeps_the_rest(sandbox) -> None:
    """删单张只删那一张，其余留着，主图跟着退到剩下的第一张。"""
    first = _post().json()["data"]["image"]
    second = _post().json()["data"]["image"]

    body = client.request(
        "DELETE",
        "/api/admin/image/c01/one",
        headers={"X-Admin-Token": TOKEN},
        json={"url": first},
    ).json()
    assert body["code"] == CODE_OK
    assert body["data"]["images"] == [second]
    assert menu_service.get_item("c01").image == second


def test_set_primary_moves_image_first(sandbox) -> None:
    """设主图把那张挪到第一位，列表卡片跟着换。"""
    first = _post().json()["data"]["image"]
    second = _post().json()["data"]["image"]

    body = client.put(
        "/api/admin/image/c01/primary",
        headers={"X-Admin-Token": TOKEN},
        json={"url": second},
    ).json()
    assert body["code"] == CODE_OK
    assert body["data"]["images"] == [second, first]
    assert menu_service.get_item("c01").image == second


def test_reset_returns_to_line_art(sandbox) -> None:
    _post()
    assert menu_service.get_item("c01").image is not None

    body = client.delete("/api/admin/image/c01", headers={"X-Admin-Token": TOKEN}).json()
    assert body["code"] == CODE_OK
    assert menu_service.get_item("c01").image is None


def test_reset_without_image_says_so(sandbox) -> None:
    body = client.delete("/api/admin/image/c01", headers={"X-Admin-Token": TOKEN}).json()
    assert body["code"] != CODE_OK


def test_reset_needs_token(sandbox) -> None:
    body = client.delete("/api/admin/image/c01").json()
    assert body["code"] == CODE_ADMIN_AUTH


def test_oversize_is_rejected(sandbox, monkeypatch) -> None:
    monkeypatch.setattr(settings, "upload_max_mb", 1)
    big = b"\x00" * (2 * 1024 * 1024)
    body = _post(payload=big).json()
    assert body["code"] == CODE_UPLOAD_INVALID
