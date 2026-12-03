"""对话接口。一句话进，返回话术、动作与重算后的全量购物车。

这里不写提示词、不写动作解析、不算钱，全部下沉到 app/ai 与 app/services。
"""

from fastapi import APIRouter

from app.ai import agent
from app.core.response import ok
from app.schemas import ChatRequest

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
def chat(payload: ChatRequest) -> dict:
    result = agent.handle(payload)
    return ok(result.model_dump())
