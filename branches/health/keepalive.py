import asyncio
import os
import urllib.request
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/")
@router.get("/health")
async def health_check():
    return {"status": "ok", "service": "my-live-tv"}


def _ping(url: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "RenderKeepAlive/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read(16)


async def keep_alive_loop():
    base_url = (os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if not base_url:
        return
    ping_url = f"{base_url}/health"
    while True:
        await asyncio.sleep(600)
        try:
            await asyncio.to_thread(_ping, ping_url)
        except Exception:
            pass
