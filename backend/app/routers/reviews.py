"""顾客评价接口。凭订单号写入，不需要登录。

为什么不做登录：这是点餐前台，下单本来就免登录，为了写评价单独拉一套
注册登录，比评价功能本身还重，而 order_no 已经能证明这一单真实存在。
"""

from fastapi import APIRouter, File, UploadFile

from app.core.config import settings
from app.core.response import (
    CODE_ITEM_NOT_FOUND,
    CODE_PARAM,
    CODE_REVIEW_INVALID,
    CODE_REVIEW_NOT_FOUND,
    CODE_UPLOAD_INVALID,
    fail,
    ok,
)
from app.schemas import ReviewIn
from app.services import gallery
from app.services import menu as menu_service
from app.services import reviews as review_service

router = APIRouter(prefix="/api", tags=["reviews"])


@router.post("/reviews")
def write_review(payload: ReviewIn) -> dict:
    """写一条评价。订单不存在、商品不在这一单、或者已经评过，都在服务层拦。"""
    # 下架商品也允许评，订单是历史事实，买过就该能说两句
    if menu_service.get_item(payload.item_id) is None:
        return fail(CODE_ITEM_NOT_FOUND, "菜单里没有这样东西")
    try:
        review = review_service.create(
            payload.order_no, payload.item_id, payload.rating, payload.content
        )
    except review_service.ReviewError as exc:
        return fail(CODE_REVIEW_INVALID, str(exc))
    return ok(review.model_dump(), "谢啦，评价收到了")


@router.post("/reviews/{review_id}/image")
async def upload_review_image(review_id: int, file: UploadFile = File(...)) -> dict:
    """给评价加一张图。先建评价再传图，图才有归属，删评价时能一并清掉。"""
    if review_service.get(review_id) is None:
        return fail(CODE_REVIEW_NOT_FOUND, "这条评价不在了")

    raw = await file.read()
    limit = settings.upload_max_mb * 1024 * 1024
    if len(raw) > limit:
        return fail(CODE_UPLOAD_INVALID, f"图片超过 {settings.upload_max_mb} MB，压一下再传")
    if not raw:
        return fail(CODE_UPLOAD_INVALID, "没收到文件")

    try:
        url = gallery.save_review_image(review_id, raw)
    except ValueError as exc:
        return fail(CODE_UPLOAD_INVALID, str(exc))

    try:
        review = review_service.add_image(review_id, url)
    except review_service.ReviewError as exc:
        # 挂不上去多半是超过三张，把刚存的文件删掉，别留垃圾
        gallery.remove_review_images([url])
        return fail(CODE_PARAM, str(exc))
    return ok(review.model_dump(), "图收到了")


@router.get("/reviews")
def read_reviews(item_id: str) -> dict:
    """某个商品的评价列表，带条数与平均分，详情页一次取全。"""
    if menu_service.get_item(item_id) is None:
        return fail(CODE_ITEM_NOT_FOUND, "菜单里没有这样东西")

    rows = review_service.list_for_item(item_id)
    count = len(rows)
    avg = round(sum(row.rating for row in rows) / count, 1) if count else 0.0
    return ok({
        "item_id": item_id,
        "count": count,
        "avg": avg,
        "rows": [row.model_dump() for row in rows],
    })
