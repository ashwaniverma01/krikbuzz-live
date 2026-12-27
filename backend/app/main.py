from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import close_db, init_db
from app.redis_client import redis_manager
from app.routers import ask, auth, chat, matches, predictions, ws
from app.simulator import simulator
from app.ws_manager import ws_hub

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    await redis_manager.connect()
    await ws_hub.start_redis_listener()
    await simulator.start_demo_loop()
    try:
        yield
    finally:
        await simulator.stop_demo_loop()
        await ws_hub.stop_redis_listener()
        await redis_manager.close()
        await close_db()


settings = get_settings()

app = FastAPI(
    title="Krikbuzz Live API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(matches.router)
app.include_router(predictions.router)
app.include_router(chat.router)
app.include_router(ask.router)
app.include_router(ws.router)
