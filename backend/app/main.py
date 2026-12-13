"""应用入口。启动：在 backend 目录执行 uvicorn app.main:app --reload --port 8000"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.routers import admin, cart, chat, health, menu, order, plan, ranking, reviews
from app.services import gallery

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

# 管理员传的商品图，直接由静态目录托管。文件名带时间戳，换图后浏览器不会拿旧的
gallery.ensure_dir()
app.mount("/uploads", StaticFiles(directory=str(gallery.UPLOAD_DIR)), name="uploads")

app.include_router(health.router)
app.include_router(menu.router)
app.include_router(cart.router)
app.include_router(chat.router)
app.include_router(order.router)
app.include_router(admin.router)
app.include_router(plan.router)
app.include_router(ranking.router)
app.include_router(reviews.router)
