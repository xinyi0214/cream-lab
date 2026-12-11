"""管理员换图接口。

没有账号体系，只有一个口令，理由写在这里免得以后有人问：
这是顾客点餐的前台，换图是低频后台动作，为它建登录页、账号表、session 过期，
工作量比整个上传功能还大，而这些东西和点单主流程一点关系都没有。
口令从环境变量读，留空就关闭入口，默认配置下这个功能是关着的。
"""

import logging

from fastapi import APIRouter, File, Header, UploadFile

from app.core.config import settings
from app.core.response import (
    CODE_ADMIN_AUTH,
    CODE_ADMIN_DISABLED,
    CODE_ITEM_NOT_FOUND,
    CODE_PARAM,
    CODE_UPLOAD_INVALID,
    fail,
    ok,
)
from app.services import gallery
from app.services import menu as menu_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _guard(token: str | None) -> dict | None:
    """口令不对就返回一个错误响应，对了返回 None。"""
    if not settings.admin_token:
        return fail(CODE_ADMIN_DISABLED, "换图入口没开，先在 backend/.env 里配上 ADMIN_TOKEN 再重启")
    if not token or token != settings.admin_token:
        return fail(CODE_ADMIN_AUTH, "口令不对")
    return None


def _known(item_id: str) -> tuple[bool, bool]:
    """商品在不在，是不是套餐里的商品。"""
    if menu_service.get_item(item_id) is not None:
        return True, True
    if menu_service.get_combo(item_id) is not None:
        return True, False
    return False, False


@router.get("/status")
def status(x_admin_token: str | None = Header(default=None)) -> dict:
    """前端输完口令先问一句对不对，顺便拿到已经传了几张。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    return ok({"enabled": True, "uploaded": gallery.uploaded_count()})


@router.post("/image/{item_id}")
async def upload(
    item_id: str,
    file: UploadFile = File(...),
    x_admin_token: str | None = Header(default=None),
) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied

    known, is_item = _known(item_id)
    if not known:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    if not is_item:
        return fail(CODE_PARAM, "套餐的图要用它里面单品的图，直接换单品就行")

    raw = await file.read()
    limit = settings.upload_max_mb * 1024 * 1024
    if len(raw) > limit:
        return fail(CODE_UPLOAD_INVALID, f"图片超过 {settings.upload_max_mb} MB，压一下再传")
    if not raw:
        return fail(CODE_UPLOAD_INVALID, "没收到文件")

    try:
        url = gallery.save(item_id, raw, settings.upload_max_side)
    except ValueError as exc:
        return fail(CODE_UPLOAD_INVALID, str(exc))

    # 菜单是进程内缓存的，换完图必须清一次，否则顾客那边还是旧图
    menu_service.reload()
    logger.info("换了图 %s -> %s", item_id, url)
    return ok({"item_id": item_id, "image": url}, "换好了")


@router.delete("/image/{item_id}")
def reset(item_id: str, x_admin_token: str | None = Header(default=None)) -> dict:
    """撤掉这张图，退回线稿。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied

    if not gallery.clear(item_id):
        return fail(CODE_PARAM, "这个商品本来就没有传过图")

    menu_service.reload()
    logger.info("撤掉图 %s", item_id)
    return ok({"item_id": item_id, "image": None}, "已经退回线稿")
