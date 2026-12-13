"""下单接口。

两处比加购更严，因为结账是钱的事：

一，金额一律用 cart 服务重算的结果，客户端传什么都不看。
二，购物车里有失效商品时直接拒单，不像加购那样丢掉脏行继续。
   加购丢一行顾客还能补，结账少一行顾客发现不了。
"""

import logging

from fastapi import APIRouter

from app.core.response import CODE_NO_STOCK, CODE_ORDER_EMPTY, CODE_PARAM, fail, ok
from app.schemas import CartRequest, OrderIn
from app.services import cart as cart_service
from app.services import orders as order_service
from app.services import stock as stock_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["order"])


@router.post("/order")
def place(payload: OrderIn) -> dict:
    result = cart_service.execute(CartRequest(cart=payload.cart, actions=[]))

    if result.rejected:
        logger.warning("下单被拒，购物车有失效行：%s", [issue.message for issue in result.rejected])
        return fail(CODE_PARAM, "购物车里有已经不供应的东西，刷新一下再结账吧。")

    if not result.cart:
        return fail(CODE_ORDER_EMPTY, "购物车是空的，先挑点东西吧。")

    try:
        order = order_service.create(
            result.cart, payload.dining, payload.remark.strip(), result.totals.discount
        )
    except stock_service.StockError as exc:
        # 库存不足是常事，不是系统故障，日志记一行就够，回一句人话
        logger.info("库存不足拒单：%s", exc)
        return fail(CODE_NO_STOCK, str(exc))
    except order_service.OrderError as exc:
        logger.warning("下单失败：%s", exc)
        return fail(CODE_ORDER_EMPTY, str(exc))

    logger.info("下单成功 %s 共 %d 件 原价 %.2f 优惠 %.2f 实收 %.2f",
                order.order_no, order.count, order.subtotal, order.discount, order.total)
    return ok(order.model_dump())
