
from contextlib import asynccontextmanager
from services.gateway.app.api.chat import router as chat_router
from fastapi import FastAPI

from services.gateway.app.core.database import init_db, close_db
from services.gateway.app.api.eval import router as eval_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield
    await close_db()


app = FastAPI(
    title="Tomato AI Gateway",
    description="Unified enterprise LLM gateway",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(chat_router)
app.include_router(eval_router)


@app.get("/")
async def root():
    return {
        "service": "Tomato AI Gateway",
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "gateway",
    }
