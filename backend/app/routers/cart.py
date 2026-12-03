"""购物车接口。客户端传购物车与动作，服务端重算后返回全量。

手动加购和 M3 的 AI 加购走同一条路径，AI 只是另一种动作来源。
"""

from fastapi import APIRouter

from app.core.response import ok
from app.schemas import CartRequest
from app.services import cart as cart_service

router = APIRouter(prefix="/api", tags=["cart"])


@router.post("/cart")
def apply_actions(payload: CartRequest) -> dict:
    result = cart_service.execute(payload)
    return ok(result.model_dump())
