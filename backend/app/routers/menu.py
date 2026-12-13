"""菜单接口。M1 的唯一接口，前端启动即取。"""

from fastapi import APIRouter

from app.core.response import ok
from app.services import menu as menu_service
from app.services import stock as stock_service

router = APIRouter(prefix="/api", tags=["menu"])


@router.get("/menu")
def get_menu() -> dict:
    data = menu_service.get_menu()
    # 顾客只看在架的。后台接口读同一份菜单但不过滤，能看到被下架的东西。
    items = [i.model_dump() for i in data.items if i.active]
    # 库存带进菜单，顾客端据此置灰售罄。默认行在 spec_key 为空串，
    # 具体规格行用规格指纹当 key，和购物车同一套规则。
    stock = stock_service.snapshot_for([i["id"] for i in items])
    for item in items:
        rows = stock.get(item["id"], {})
        item["stock"] = {
            "default": rows.get("", 0),
            "specs": {key: qty for key, qty in rows.items() if key},
        }
    return ok(
        {
            "version": data.version,
            "currency": data.currency,
            "combo_discount": data.combo_discount,
            "categories": [c.model_dump() for c in data.categories],
            "items": items,
            "combos": [c.model_dump() for c in data.combos if c.active],
        }
    )
