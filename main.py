"""
TRUNK — Minimal connector only.
All logic lives in isolated folders under branches/.
"""
import os
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from branches.health.keepalive import router as health_router, keep_alive_loop
from branches.schedule.clock import router as schedule_router
from branches.bots.pool import router as bots_router
from branches.p2p.router import router as p2p_router
from branches.stream.player import router as stream_router, shutdown_stream_clients
from branches.web.app import router as web_router
from branches.indexer.auto_sync import router as indexer_router, start_indexer, stop_indexer


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(keep_alive_loop())
    start_indexer()
    yield
    await stop_indexer()
    task.cancel()
    await shutdown_stream_clients()


app = FastAPI(
    title="ToonVault Live TV — Traffic Cop",
    version="3.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Connect branches to trunk
app.include_router(web_router)
app.include_router(health_router)
app.include_router(schedule_router)
app.include_router(bots_router)
app.include_router(p2p_router)
app.include_router(stream_router)
app.include_router(indexer_router)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
