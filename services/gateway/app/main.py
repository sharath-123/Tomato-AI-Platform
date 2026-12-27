
from contextlib import asynccontextmanager

from fastapi import FastAPI

from services.gateway.app.api.chat import router as chat_router
from services.gateway.app.api.eval import router as eval_router
from services.gateway.app.api.prompts import router as prompts_router
from services.gateway.app.api.metrics import router as metrics_router
from fastapi.middleware.cors import CORSMiddleware
from services.gateway.app.core.config import settings

from services.gateway.app.core.database import (
    init_db,
    close_db,
)

from services.gateway.app.core.redis_client import (
    check_redis_connection,
    close_redis_connection,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()

    redis_ready = await check_redis_connection()

    if not redis_ready:
        await close_db()
        raise RuntimeError("Redis connection failed")

    print("Tomato AI: PostgreSQL connected")
    print("Tomato AI: Redis connected")

    yield

    await close_redis_connection()
    await close_db()


app = FastAPI(
    title="Tomato AI Gateway",
    description="Unified enterprise LLM gateway",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.cors_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Tomato-Admin-Key"],
)


app.include_router(chat_router)
app.include_router(eval_router)
app.include_router(prompts_router)
app.include_router(metrics_router)


@app.get("/")
async def root():
    return {
        "service": "Tomato AI Gateway",
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/health")
async def health():
    redis_ready = await check_redis_connection()

    return {
        "status": "healthy" if redis_ready else "degraded",
        "service": "gateway",
        "redis": "connected" if redis_ready else "disconnected",
    }
