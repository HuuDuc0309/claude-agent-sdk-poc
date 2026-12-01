import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes.chat import router as chat_router

logging.basicConfig(level=settings.log_level)

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)


@app.get("/health")
async def health() -> dict:
    """Kiểm tra nhanh: backend sống, cấu hình đã đọc đúng chưa."""
    return {
        "status": "ok",
        "model": settings.model,
        "permission_mode": settings.permission_mode,
        "workdir": str(settings.workdir),
        "allowed_tools": settings.allowed_tools,
    }