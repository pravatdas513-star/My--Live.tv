"""
TRUNK - Minimal connector only.
All logic lives in isolated folders under branches/.
"""
import asyncio
import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from branches.health.keepalive import router as health_router, keep_alive_loop
from branches.schedule.clock import router as schedule_router
from branches.bots.pool import router as bots_router
from branches.p2p.router import router as p2p_router
from branches.stream.player import router as stream_router, shutdown_stream_clients
from branches.indexer.auto_sync import router as indexer_router, start_indexer, stop_indexer
from branches.security.guard import verify_signature, encrypt_json

ENCRYPTED_PATHS = {"/api/bots/assign", "/api/schedule/now"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(keep_alive_loop())
    start_indexer()
    yield
    await stop_indexer()
    task.cancel()
    await shutdown_stream_clients()


app = FastAPI(
    title="MyLiveTV",
    version="4.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    path = request.url.path
    if path == "/health":
        return await call_next(request)

    if path.startswith("/api/"):
        ts = request.headers.get("X-App-Ts", "")
        sig = request.headers.get("X-App-Sig", "")
        if not verify_signature(request.method, path, ts, sig):
            return JSONResponse(status_code=403, content={"detail": "Forbidden"})

    response = await call_next(request)

    if path in ENCRYPTED_PATHS and response.status_code == 200:
        body = b""
        async for chunk in response.body_iterator:
            body += chunk
        try:
            parsed = json.loads(body.decode("utf-8"))
            wrapped = encrypt_json(parsed)
            return JSONResponse(status_code=200, content=wrapped)
        except Exception:
            return JSONResponse(status_code=500, content={"detail": "Encryption error"})

    return response


# Connect API branches to trunk (web player removed)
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
