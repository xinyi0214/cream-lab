"""只读配餐接口。详情弹层用它出推荐搭配，不碰购物车。

对话接口里的配餐会连着改购物车，详情弹层只是看一眼，不能复用那条路。
这里直接调 services/planner.py 这个纯计算函数，不经过模型，所以快且确定。
"""

from fastapi import APIRouter

from app.core.response import ok
from app.schemas import PlanOut, PlanRequestIn
from app.services import menu as menu_service
from app.services import planner

router = APIRouter(prefix="/api", tags=["plan"])


@router.post("/plan")
def get_plan(payload: PlanRequestIn) -> dict:
    request = planner.PlanRequest(
        people=payload.people,
        budget=payload.budget,
        sweetness=payload.sweetness,
        avoid_tags=tuple(payload.avoid_tags),
    )
    result = planner.plan(request, menu_service.get_menu())
    out = PlanOut(
        people=request.people,
        budget=request.budget,
        total=result.total,
        count=result.count,
        remaining=result.remaining,
        reason=result.reason,
        relaxed=result.relaxed_sweetness,
        source="planner",
        lines=[
            {
                "item_id": line.item_id,
                "name": line.name,
                "qty": line.qty,
                "unit": line.unit,
                "cat": line.cat,
                "line_total": line.line_total,
            }
            for line in result.lines
        ],
    )
    return ok(out.model_dump())
