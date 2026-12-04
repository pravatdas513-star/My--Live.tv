"""
BRANCH: stream
Brain-only config endpoint for 100% Browser-Direct MTProto streaming.
Render serves ZERO bytes of video; each user's browser streams directly from Telegram.
"""
import os
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from branches.config.settings import get_bot_tokens
from branches.schedule.clock import get_live_state

router = APIRouter(prefix="/api/stream", tags=["stream"])

_rr_index = 0


async def shutdown_stream_clients():
    # No server-side Pyrogram clients anymore; kept for main.py compatibility.
    pass


@router.get("/config")
async def get_direct_stream_config():
    global _rr_index
    api_id = os.getenv("API_ID")
    api_hash = os.getenv("API_HASH")
    tokens = get_bot_tokens()
    if not api_id or not api_hash or not tokens:
        raise HTTPException(
            status_code=503,
            detail="Streaming not configured (missing API_ID, API_HASH, or BOT_TOKENS)",
        )
    token = tokens[_rr_index % len(tokens)]
    _rr_index += 1

    vault_id = None
    for ch in (1, 2, 3):
        st = get_live_state(ch)
        if st.get("vault_id"):
            vault_id = int(st["vault_id"])
            break

    return JSONResponse(
        content={
            "api_id": int(api_id),
            "api_hash": api_hash,
            "bot_token": token,
            "vault_id": vault_id,
        },
        headers={"Cache-Control": "no-store"},
    )
