"""
BRANCH: stream
MTProto (Pyrogram) video streaming endpoint with HTTP Range support.
Rotates across worker bots from BOT_TOKENS to stream full-size Vault videos.
"""
import asyncio
import os
from typing import List, Optional, Tuple
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
import pyrogram.utils
from pyrogram import Client

from branches.config.settings import get_bot_tokens
from branches.schedule.clock import get_live_state


# Fix Pyrogram's hardcoded MIN_CHANNEL_ID limit for newer -1003... Telegram channels
def _patched_get_peer_type(peer_id: int) -> str:
    peer_id_str = str(peer_id)
    if not peer_id_str.startswith("-"):
        return "user"
    if peer_id_str.startswith("-100"):
        return "channel"
    return "chat"


pyrogram.utils.get_peer_type = _patched_get_peer_type

router = APIRouter(prefix="/api/stream", tags=["stream"])

CHUNK_SIZE = 1024 * 1024  # Pyrogram stream_media uses 1 MB chunks
MAX_ACTIVE_CLIENTS = 3    # Keep RAM low on Render free tier

_clients: List[Client] = []
_init_lock = asyncio.Lock()
_rr_index = 0
_init_errors: List[str] = []


async def _get_client() -> Client:
    global _rr_index
    async with _init_lock:
        if not _clients:
            _init_errors.clear()
            api_id = os.getenv("API_ID")
            api_hash = os.getenv("API_HASH")
            tokens = get_bot_tokens()
            if not api_id or not api_hash or not tokens:
                raise HTTPException(
                    status_code=503,
                    detail="Streaming not configured (missing API_ID, API_HASH, or BOT_TOKENS)",
                )
            for idx, tok in enumerate(tokens[:MAX_ACTIVE_CLIENTS]):
                cli = Client(
                    name=f"worker_{idx}",
                    api_id=int(api_id),
                    api_hash=api_hash,
                    bot_token=tok,
                    in_memory=True,
                    no_updates=True,
                )
                try:
                    await cli.start()
                    _clients.append(cli)
                except Exception as e:
                    _init_errors.append(f"worker_{idx}: {type(e).__name__}: {e}")

            if not _clients:
                raise HTTPException(
                    status_code=503,
                    detail=f"All worker bots failed to start: {'; '.join(_init_errors)}",
                )

    client = _clients[_rr_index % len(_clients)]
    _rr_index += 1
    return client


async def shutdown_stream_clients():
    for cli in _clients:
        try:
            await cli.stop()
        except Exception:
            pass
    _clients.clear()


def _parse_range(range_header: Optional[str], file_size: int) -> Tuple[int, int]:
    if not range_header or not range_header.startswith("bytes="):
        return 0, file_size - 1
    spec = range_header.replace("bytes=", "", 1).split(",")[0].strip()
    start_s, end_s = spec.split("-", 1)
    start = int(start_s) if start_s else 0
    end = int(end_s) if end_s else file_size - 1
    if start < 0:
        start = 0
    if end >= file_size:
        end = file_size - 1
    if start > end:
        raise HTTPException(status_code=416, detail="Requested Range Not Satisfiable")
    return start, end


async def _stream_message(vault_id: int, message_id: int, request: Request) -> StreamingResponse:
    client = await _get_client()
    try:
        msg = await client.get_messages(vault_id, message_id)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Telegram get_messages({vault_id}, {message_id}) failed: {type(e).__name__}: {e}",
        )

    if not msg or msg.empty:
        raise HTTPException(status_code=404, detail="Video message not found in Vault")

    media = msg.video or msg.document
    if not media or not getattr(media, "file_size", None):
        raise HTTPException(status_code=404, detail="Message does not contain a video")

    file_size: int = media.file_size
    mime_type: str = getattr(media, "mime_type", None) or "video/mp4"
    if mime_type == "video/x-matroska":
        mime_type = "video/mp4"

    range_header = request.headers.get("range")
    start, end = _parse_range(range_header, file_size)
    length = end - start + 1

    first_chunk = start // CHUNK_SIZE
    last_chunk = end // CHUNK_SIZE
    chunk_count = last_chunk - first_chunk + 1
    skip_first = start % CHUNK_SIZE

    async def body_iter():
        remaining = length
        is_first = True
        async for chunk in client.stream_media(msg, offset=first_chunk, limit=chunk_count):
            if is_first:
                chunk = chunk[skip_first:]
                is_first = False
            if len(chunk) > remaining:
                chunk = chunk[:remaining]
            if chunk:
                yield chunk
                remaining -= len(chunk)
            if remaining <= 0:
                break

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Cache-Control": "no-store",
    }
    if range_header:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        return StreamingResponse(body_iter(), status_code=206, media_type=mime_type, headers=headers)

    return StreamingResponse(body_iter(), status_code=200, media_type=mime_type, headers=headers)


@router.get("/{channel_id}")
async def stream_live_channel(channel_id: int, request: Request):
    state = get_live_state(channel_id)
    msg_id = state.get("message_id")
    vault_id = state.get("vault_id")
    if not msg_id or not vault_id:
        raise HTTPException(status_code=404, detail=f"No episodes linked yet for {state.get('show')}")
    return await _stream_message(int(vault_id), int(msg_id), request)
