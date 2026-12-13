"""管理员换图接口。

没有账号体系，只有一个口令，理由写在这里免得以后有人问：
这是顾客点餐的前台，换图是低频后台动作，为它建登录页、账号表、session 过期，
工作量比整个上传功能还大，而这些东西和点单主流程一点关系都没有。
口令从环境变量读，留空就关闭入口，默认配置下这个功能是关着的。
"""

import logging

from fastapi import APIRouter, Body, File, Header, UploadFile

from app.core.config import settings
from app.core.response import (
    CODE_ADMIN_AUTH,
    CODE_ADMIN_DISABLED,
    CODE_COMBO_BROKEN,
    CODE_DUPLICATE_ID,
    CODE_ITEM_NOT_FOUND,
    CODE_PARAM,
    CODE_REVIEW_NOT_FOUND,
    CODE_UPLOAD_INVALID,
    fail,
    ok,
)
from app.schemas import Combo, ComboIn, ComboPick, MenuItem, MenuItemIn, ReviewReplyIn, StockIn
from app.services import gallery
from app.services import menu as menu_service
from app.services import reviews as review_service
from app.services import stock as stock_service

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
    """给商品追加一张图。多图之后这里是加不是换，要换先删掉那张再传。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied

    known, _ = _known(item_id)
    if not known:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    # 套餐有自己的主图，展开后成员仍然用各自单品的图，两条映射互不干扰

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
    logger.info("加了图 %s -> %s", item_id, url)
    return ok({"item_id": item_id, "image": url, "images": gallery.images_of(item_id)}, "传好了")


@router.delete("/image/{item_id}/one")
def remove_one_image(item_id: str, payload: dict = Body(...),
                     x_admin_token: str | None = Header(default=None)) -> dict:
    """删掉多图里的某一张。body 给 url。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied

    known, _ = _known(item_id)
    if not known:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    url = payload.get("url")
    if not isinstance(url, str) or not url:
        return fail(CODE_PARAM, "要告诉我是哪一张")

    if not gallery.remove_image(item_id, url):
        return fail(CODE_PARAM, "这张图不在这个条目里")

    menu_service.reload()
    logger.info("删掉一张图 %s %s", item_id, url)
    return ok({"item_id": item_id, "images": gallery.images_of(item_id)}, "删掉了")


@router.put("/image/{item_id}/primary")
def set_primary_image(item_id: str, payload: dict = Body(...),
                      x_admin_token: str | None = Header(default=None)) -> dict:
    """把某张图设成主图，列表卡片用这一张。body 给 url。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied

    known, _ = _known(item_id)
    if not known:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    url = payload.get("url")
    if not isinstance(url, str) or not url:
        return fail(CODE_PARAM, "要告诉我是哪一张")

    if not gallery.set_primary(item_id, url):
        return fail(CODE_PARAM, "这张图不在这个条目里")

    menu_service.reload()
    logger.info("设主图 %s %s", item_id, url)
    return ok({"item_id": item_id, "images": gallery.images_of(item_id)}, "设好了")


@router.delete("/image/{item_id}")
def reset(item_id: str, x_admin_token: str | None = Header(default=None)) -> dict:
    """撤掉这张图，退回线稿。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied

    known, _ = _known(item_id)
    if not known:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    if not gallery.clear(item_id):
        return fail(CODE_PARAM, "这个条目本来就没有传过图")

    menu_service.reload()
    logger.info("撤掉图 %s", item_id)
    return ok({"item_id": item_id, "image": None}, "已经退回线稿")


# ---------- 商品与套餐管理 ----------


def _next_id(prefix: str, ids: set[str]) -> str:
    """生成不撞车的新 id。按序号找第一个空位，不用时间戳，读着顺。"""
    for num in range(1, 10000):
        candidate = f"{prefix}{num:02d}"
        if candidate not in ids:
            return candidate
    raise ValueError("编号用完了")


@router.get("/menu")
def admin_menu(x_admin_token: str | None = Header(default=None)) -> dict:
    """后台读整份菜单，含下架商品，管理员要能看到全貌。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    data = menu_service.get_menu()
    return ok({
        "version": data.version,
        "currency": data.currency,
        "combo_discount": data.combo_discount,
        "categories": [c.model_dump() for c in data.categories],
        "items": [i.model_dump() for i in data.items],
        "combos": [c.model_dump() for c in data.combos],
    })


@router.post("/item")
def add_item(payload: MenuItemIn, x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    menu = menu_service.get_menu()
    if payload.cat not in menu_service.category_ids():
        return fail(CODE_PARAM, f"没有 {payload.cat} 这个分类")
    item_id = _next_id("x", {item.id for item in menu.items} | {c.id for c in menu.combos})
    item = MenuItem(id=item_id, **payload.model_dump())
    menu_service.save(menu.model_copy(update={"items": [*menu.items, item]}))
    stock_service.set_qty(item_id, "", payload.stock)
    logger.info("上架商品 %s %s", item_id, item.name)
    return ok(item.model_dump(), "上架好了")


@router.put("/item/{item_id}")
def edit_item(item_id: str, payload: MenuItemIn,
              x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    menu = menu_service.get_menu()
    pos = next((i for i, item in enumerate(menu.items) if item.id == item_id), None)
    if pos is None:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    if payload.cat not in menu_service.category_ids():
        return fail(CODE_PARAM, f"没有 {payload.cat} 这个分类")
    old = menu.items[pos]
    updated = MenuItem(id=item_id, **payload.model_dump())
    # 图片由 gallery 管，编辑商品不碰它，否则一保存就把管理员传的图抹掉
    updated = updated.model_copy(update={"image": old.image, "images": old.images})
    items = list(menu.items)
    items[pos] = updated
    menu_service.save(menu.model_copy(update={"items": items}))
    # 库存是运营数据，不随商品编辑覆盖，改库存走专门的接口
    logger.info("编辑商品 %s", item_id)
    return ok(updated.model_dump(), "改好了")


@router.put("/item/{item_id}/active")
def set_item_active(item_id: str, payload: dict = Body(...),
                    x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    active = payload.get("active")
    if not isinstance(active, bool):
        return fail(CODE_PARAM, "active 必须是 true 或 false")
    menu = menu_service.get_menu()
    pos = next((i for i, item in enumerate(menu.items) if item.id == item_id), None)
    if pos is None:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    items = list(menu.items)
    items[pos] = items[pos].model_copy(update={"active": active})
    # 下架套餐里含这个商品时，套餐会点不了，这里把受影响的套餐一并下架，
    # 免得顾客点开一个永远凑不齐的套餐
    combos = list(menu.combos)
    for i, combo in enumerate(combos):
        if not active and any(p.item_id == item_id for p in combo.items):
            combos[i] = combo.model_copy(update={"active": False})
    menu_service.save(menu.model_copy(update={"items": items, "combos": combos}))
    logger.info("商品 %s 上架状态改为 %s", item_id, active)
    return ok({"item_id": item_id, "active": active}, "改好了")


@router.get("/stock")
def list_stock(x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    return ok({"rows": stock_service.snapshot()})


@router.put("/stock/{item_id}")
def update_stock(item_id: str, payload: StockIn,
                 x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    known, is_item = _known(item_id)
    if not known:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有 {item_id}")
    if not is_item:
        return fail(CODE_PARAM, "套餐不单独设库存，改它里面商品的库存就行")
    stock_service.set_qty(item_id, payload.spec_key, payload.qty)
    logger.info("改库存 %s %s -> %d", item_id, payload.spec_key or "默认", payload.qty)
    return ok({"item_id": item_id, **payload.model_dump()}, "改好了")


@router.post("/combo")
def add_combo(payload: ComboIn, x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    if not payload.items:
        return fail(CODE_COMBO_BROKEN, "套餐里至少放一样东西")
    menu = menu_service.get_menu()
    index = {item.id for item in menu.items}
    unknown = [pick.item_id for pick in payload.items if pick.item_id not in index]
    if unknown:
        return fail(CODE_COMBO_BROKEN, f"套餐引用了不存在的商品 {unknown}")
    combo_id = _next_id("cb", {item.id for item in menu.items} | {c.id for c in menu.combos})
    combo = Combo(id=combo_id, **payload.model_dump())
    menu_service.save(menu.model_copy(update={"combos": [*menu.combos, combo]}))
    logger.info("上架套餐 %s %s", combo_id, combo.name)
    return ok(combo.model_dump(), "上架好了")


@router.put("/combo/{combo_id}")
def edit_combo(combo_id: str, payload: ComboIn,
               x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    menu = menu_service.get_menu()
    pos = next((i for i, combo in enumerate(menu.combos) if combo.id == combo_id), None)
    if pos is None:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有套餐 {combo_id}")
    index = {item.id for item in menu.items}
    unknown = [pick.item_id for pick in payload.items if pick.item_id not in index]
    if unknown:
        return fail(CODE_COMBO_BROKEN, f"套餐引用了不存在的商品 {unknown}")
    old = menu.combos[pos]
    updated = Combo(id=combo_id, **payload.model_dump())
    updated = updated.model_copy(update={"image": old.image})
    combos = list(menu.combos)
    combos[pos] = updated
    menu_service.save(menu.model_copy(update={"combos": combos}))
    menu_service.reload()
    logger.info("编辑套餐 %s", combo_id)
    return ok(updated.model_dump(), "改好了")


@router.put("/combo/{combo_id}/active")
def set_combo_active(combo_id: str, payload: dict = Body(...),
                     x_admin_token: str | None = Header(default=None)) -> dict:
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    active = payload.get("active")
    if not isinstance(active, bool):
        return fail(CODE_PARAM, "active 必须是 true 或 false")
    menu = menu_service.get_menu()
    pos = next((i for i, combo in enumerate(menu.combos) if combo.id == combo_id), None)
    if pos is None:
        return fail(CODE_ITEM_NOT_FOUND, f"菜单里没有套餐 {combo_id}")
    combos = list(menu.combos)
    combos[pos] = combos[pos].model_copy(update={"active": active})
    menu_service.save(menu.model_copy(update={"combos": combos}))
    logger.info("套餐 %s 上架状态改为 %s", combo_id, active)
    return ok({"combo_id": combo_id, "active": active}, "改好了")


# ---------- 评价管理 ----------


@router.get("/reviews")
def list_reviews(item_id: str | None = None,
                 x_admin_token: str | None = Header(default=None)) -> dict:
    """后台看评价，可按商品筛。带着回复和评价图一起给。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    rows = review_service.all_reviews(item_id)
    return ok({"rows": [row.model_dump() for row in rows]})


@router.post("/reviews/{review_id}/reply")
def reply_review(review_id: int, payload: ReviewReplyIn,
                 x_admin_token: str | None = Header(default=None)) -> dict:
    """回复评价。传空串就是撤掉回复。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    try:
        review = review_service.reply(review_id, payload.reply)
    except review_service.ReviewError as exc:
        return fail(CODE_REVIEW_NOT_FOUND, str(exc))
    logger.info("回复评价 %s", review_id)
    return ok(review.model_dump(), "回复好了")


@router.delete("/reviews/{review_id}")
def delete_review(review_id: int,
                  x_admin_token: str | None = Header(default=None)) -> dict:
    """删评价，连带把它用过的图一起清掉，不留垃圾文件。"""
    denied = _guard(x_admin_token)
    if denied is not None:
        return denied
    try:
        urls = review_service.remove(review_id)
    except review_service.ReviewError as exc:
        return fail(CODE_REVIEW_NOT_FOUND, str(exc))
    gallery.remove_review_images(urls)
    logger.info("删除评价 %s，连带 %d 张图", review_id, len(urls))
    return ok({"id": review_id}, "删掉了")
