"""菜单接口。M1 的唯一接口，前端启动即取。"""

from fastapi import APIRouter

from app.core.response import ok
from app.services import menu as menu_service

router = APIRouter(prefix="/api", tags=["menu"])


@router.get("/menu")
def get_menu() -> dict:
    data = menu_service.get_menu()
    return ok(
        {
            "version": data.version,
            "currency": data.currency,
            "combo_discount": data.combo_discount,
            "categories": [c.model_dump() for c in data.categories],
            "items": [i.model_dump() for i in data.items],
            "combos": [c.model_dump() for c in data.combos],
        }
    )
