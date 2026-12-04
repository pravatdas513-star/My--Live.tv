"""
BRANCH: stream
MTProto (Pyrogram) video streaming endpoint with HTTP Range support
and on-the-fly multi-audio track switching via ffmpeg (-c:v copy).
"""
import asyncio
import os
import re
from typing import Dict, List, Optional, Tuple
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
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
_tracks_cache: Dict[Tuple[int, int], List[Dict[str, object]]] = {}

LANG_NAMES = {
    "hin": "Hindi", "hi": "Hindi",
    "eng": "English", "en": "English",
    "tam": "Tamil", "ta": "Tamil",
    "tel": "Telugu", "te": "Telugu",
    "jpn": "Japanese", "ja": "Japanese",
    "ben": "Bengali", "bn": "Bengali",
    "mar": "Marathi", "mr": "Marathi",
    "mal": "Malayalam", "ml": "Malayalam",
    "kan": "Kannada", "kn": "Kannada",
    "kor": "Korean", "ko": "Korean",
    "und": "Default",
}


def _get_ffmpeg_bin() -> Optional[str]:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _local_stream_url(channel_id: int) -> str:
    port = os.getenv("PORT", "10000")
    return f"http://127.0.0.1:{port}/api/stream/{channel_id}?raw=1"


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


def _parse_audio_tracks(stderr_text: str) -> List[Dict[str, object]]:
    tracks: List[Dict[str, object]] = []
    lines = stderr_text.splitlines()
    audio_idx = 0
    for i, line in enumerate(lines):
        m = re.search(r"Stream #0:\d+(?:\(([^)]+)\))?.*?: Audio:", line)
        if not m:
            continue
        lang_code = (m.group(1) or "und").strip().lower()
        base_label = LANG_NAMES.get(lang_code, lang_code.upper())
        title = ""
        for j in range(i + 1, min(i + 6, len(lines))):
            if "Stream #" in lines[j]:
                break
            tm = re.search(r"title\s*:\s*(.+)", lines[j], re.IGNORECASE)
            if tm:
                title = tm.group(1).strip()
                break
        if title and title.lower() not in (base_label.lower(), "stereo", "aac"):
            label = title if base_label == "Default" else f"{base_label} ({title})"
        else:
            label = base_label if base_label != "Default" else f"Track {audio_idx + 1}"
        tracks.append({"index": audio_idx, "lang": lang_code, "label": label})
        audio_idx += 1
    return tracks


@router.get("/{channel_id}/tracks")
async def get_channel_tracks(channel_id: int):
    state = get_live_state(channel_id)
    msg_id = state.get("message_id")
    vault_id = state.get("vault_id")
    if not msg_id or not vault_id:
        return JSONResponse(content={"audio": []})

    cache_key = (int(vault_id), int(msg_id))
    if cache_key in _tracks_cache:
        return JSONResponse(content={"audio": _tracks_cache[cache_key]})

    ffmpeg_bin = _get_ffmpeg_bin()
    if not ffmpeg_bin:
        return JSONResponse(content={"audio": []})

    url = _local_stream_url(channel_id)
    try:
        proc = await asyncio.create_subprocess_exec(
            ffmpeg_bin, "-hide_banner", "-i", url,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=15)
        tracks = _parse_audio_tracks(stderr_bytes.decode("utf-8", errors="replace"))
        if tracks:
            _tracks_cache[cache_key] = tracks
        return JSONResponse(content={"audio": tracks})
    except Exception:
        return JSONResponse(content={"audio": []})


async def _stream_remuxed_audio(channel_id: int, audio_idx: int, seek_sec: int) -> StreamingResponse:
    ffmpeg_bin = _get_ffmpeg_bin()
    if not ffmpeg_bin:
        raise HTTPException(status_code=503, detail="ffmpeg not available for audio switching")

    url = _local_stream_url(channel_id)
    cmd = [ffmpeg_bin, "-hide_banner", "-loglevel", "error"]
    if seek_sec > 0:
        cmd += ["-ss", str(seek_sec)]
    cmd += [
        "-i", url,
        "-map", "0:v:0",
        "-map", f"0:a:{audio_idx}",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "frag_keyframe+empty_moov+default_base_moof",
        "-f", "mp4",
        "pipe:1",
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )

    async def gen():
        try:
            while True:
                chunk = await proc.stdout.read(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except Exception:
                    pass
                await proc.wait()

    return StreamingResponse(
        gen(),
        status_code=200,
        media_type="video/mp4",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{channel_id}")
async def stream_live_channel(
    channel_id: int,
    request: Request,
    audio: Optional[int] = Query(default=None, ge=0),
    ss: int = Query(default=0, ge=0),
    raw: int = Query(default=0),
):
    state = get_live_state(channel_id)
    msg_id = state.get("message_id")
    vault_id = state.get("vault_id")
    if not msg_id or not vault_id:
        raise HTTPException(status_code=404, detail=f"No episodes linked yet for {state.get('show')}")

    if raw == 0 and audio is not None and audio > 0:
        return await _stream_remuxed_audio(channel_id, audio, ss)

    return await _stream_message(int(vault_id), int(msg_id), request)
