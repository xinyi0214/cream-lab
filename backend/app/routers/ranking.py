"""排行榜接口。购买榜按订单行数，好评榜按评价平均分。"""

from fastapi import APIRouter

from app.core.response import ok
from app.services import menu as menu_service
from app.services import orders as order_service
from app.services import reviews as review_service

router = APIRouter(prefix="/api", tags=["ranking"])


@router.get("/ranking/purchases")
def purchase_ranking() -> dict:
    """购买次数榜，按订单行数统计，只含在架商品。

    返回 [{item_id, name, image, count}]，按购买次数降序。
    下架商品不在榜上，顾客点过去也会 404，不如一开始就不给。
    """
    counts = order_service.purchase_counts()
    items = {item.id: item for item in menu_service.get_menu().items if item.active}
    ranked = []
    for item_id, count in counts.items():
        item = items.get(item_id)
        if item is None:
            continue
        ranked.append({
            "item_id": item_id,
            "name": item.name,
            "image": item.image,
            "count": count,
        })
    ranked.sort(key=lambda row: (-row["count"], row["item_id"]))
    return ok({"rows": ranked})


@router.get("/ranking/ratings")
def rating_ranking() -> dict:
    """好评榜，按评价平均分降序，同分看条数多的在前。

    门槛的意义：一条五星就能把平均分顶到 5.0，不设门槛的话榜单会变成
    「谁碰巧被评过一次谁第一」，看着热闹却没有参考价值。所以要求至少
    min_count 条评价才上榜，门槛一并返给前端，空榜时能说明原因。
    """
    stats = review_service.stats()
    items = {item.id: item for item in menu_service.get_menu().items if item.active}
    ranked = []
    for item_id, stat in stats.items():
        if stat["count"] < review_service.MIN_RANK_COUNT:
            continue
        item = items.get(item_id)
        if item is None:
            continue
        ranked.append({
            "item_id": item_id,
            "name": item.name,
            "image": item.image,
            "avg": stat["avg"],
            "count": stat["count"],
        })
    ranked.sort(key=lambda row: (-row["avg"], -row["count"], row["item_id"]))
    return ok({"rows": ranked, "min_count": review_service.MIN_RANK_COUNT})
