"""健康检查。M0 的唯一接口，用来验证前后端能互通。"""

from datetime import datetime

from fastapi import APIRouter

from app.core.config import settings
from app.core.response import ok

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict:
    return ok(
        {
            "status": "ok",
            "module": "M0",
            "app": settings.app_name,
            "version": settings.version,
            "llm_configured": bool(settings.llm_api_key),
            "server_time": datetime.now().isoformat(timespec="seconds"),
        }
    )
