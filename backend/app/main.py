from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, chat, knowledge, monitor, orders, sessions, tickets
from app.config import get_settings
from app.core.exceptions import AppError
from app.database import AsyncSessionLocal, init_db
from app.services.seed import seed_database_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.configure_langsmith_env()
    await init_db()
    async with AsyncSessionLocal() as db:
        await seed_database_if_empty(db)
    yield


app = FastAPI(
    title="智能客服 Agent 后端 API",
    description="LangGraph + Hybrid RAG + Tool Executor + Ticket/HITL + Model Fallback + Full-Link Tracing",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def handle_app_error(_req: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(sessions.router)
app.include_router(orders.router)
app.include_router(tickets.router)
app.include_router(knowledge.router)
app.include_router(monitor.router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "cs-agent-backend"}
