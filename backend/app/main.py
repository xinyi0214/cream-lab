"""应用入口。启动：在 backend 目录执行 uvicorn app.main:app --reload --port 8000"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import cart, chat, health, menu, order

app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="奶油研究所 · 智能点单后端",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(menu.router)
app.include_router(cart.router)
app.include_router(chat.router)
app.include_router(order.router)
