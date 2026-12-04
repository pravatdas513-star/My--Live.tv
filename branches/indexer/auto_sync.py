"""
BRANCH: indexer
Zero-FloodWait automatic Vault indexer.
- Catches new videos uploaded/forwarded to Vault in real time via Bot API long-polling.
- Matches show name from caption/filename and updates clock.SHOW_EPISODES live in memory.
- Debounces saves (15s after last upload) into one pinned vault_index.json inside Vault
  so updates survive Render restarts with $0 database cost.
"""
import asyncio
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional
from fastapi import APIRouter

from branches.config.settings import get_bot_tokens
from branches.schedule import clock

router = APIRouter(prefix="/api/indexer", tags=["indexer"])

VAULT_ID = clock.VAULT_ID
INDEX_TAG = "#VAULT_INDEX"
DEBOUNCE_SECONDS = 15.0
DEAD_MESSAGE_IDS = {4713}

# Keyword patterns (lowercase) -> exact show name in clock.SHOW_EPISODES
SHOW_KEYWORDS: Dict[str, List[str]] = {
    "Ben 10": ["ben 10", "ben10"],
    "Oggy and the Cockroaches": ["oggy"],
    "Tom and Jerry": ["tom and jerry", "tom & jerry", "tom_and_jerry"],
    "Scooby-Doo": ["scooby"],
    "Zig & Sharko": ["zig", "sharko"],
    "Courage the Cowardly Dog": ["courage"],
    "Doraemon": ["doraemon", "doremon"],
    "Shaun the Sheep": ["shaun the sheep", "shaun"],
    "Pink Panther": ["pink panther", "pink_panther"],
    "Haddi Mera Buddy": ["haddi", "grim adventures"],
    "Monster Kid": ["monster kid", "monster_kid", "kaibutsu"],
    "Beyblade": ["beyblade"],
    "Shin-chan": ["shin-chan", "shinchan", "shin chan"],
    "Perman": ["perman"],
    "Ninja Hattori": ["hattori"],
    "Luckyman": ["luckyman", "lucky man"],
    "Kiteretsu": ["kiteretsu"],
    "Pokémon": ["pokemon", "pokémon"],
}

_indexer_task: Optional[asyncio.Task] = None
_state = {
    "running": False,
    "loaded_from_pin": False,
    "added_this_session": 0,
    "last_added": None,
    "last_saved_at": None,
    "last_error": None,
}


def _match_show(text: str) -> Optional[str]:
    low = (text or "").lower()
    for show_name, keywords in SHOW_KEYWORDS.items():
        if any(k in low for k in keywords):
            return show_name
    return None


def _tg_call_sync(token: str, method: str, params: Optional[dict] = None, timeout: int = 35) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8") if params else None
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _tg_upload_index_sync(token: str, payload: dict) -> dict:
    boundary = "----MyLiveTVVaultIndexBoundary"
    json_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")

    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{VAULT_ID}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{INDEX_TAG}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"disable_notification\"\r\n\r\ntrue\r\n".encode(),
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"document\"; filename=\"vault_index.json\"\r\n"
            f"Content-Type: application/json\r\n\r\n"
        ).encode() + json_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _tg_download_file_sync(token: str, file_id: str) -> Optional[dict]:
    info = _tg_call_sync(token, "getFile", {"file_id": file_id}, timeout=20)
    file_path = (info.get("result") or {}).get("file_path")
    if not file_path:
        return None
    url = f"https://api.telegram.org/file/bot{token}/{file_path}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _merge_index(saved_map: dict) -> int:
    added = 0
    for show_name, ids in saved_map.items():
        if show_name not in clock.SHOW_EPISODES or not isinstance(ids, list):
            continue
        existing = set(clock.SHOW_EPISODES[show_name])
        new_ids = [
            int(i) for i in ids
            if isinstance(i, int) and i not in existing and i not in DEAD_MESSAGE_IDS
        ]
        if new_ids:
            clock.SHOW_EPISODES[show_name].extend(new_ids)
            clock.SHOW_EPISODES[show_name].sort()
            added += len(new_ids)
    return added


async def _load_pinned_index(token: str) -> None:
    try:
        res = await asyncio.to_thread(_tg_call_sync, token, "getChat", {"chat_id": VAULT_ID}, 20)
        pinned = (res.get("result") or {}).get("pinned_message") or {}
        doc = pinned.get("document") or {}
        caption = pinned.get("caption") or ""
        if doc.get("file_id") and (INDEX_TAG in caption or doc.get("file_name") == "vault_index.json"):
            saved = await asyncio.to_thread(_tg_download_file_sync, token, doc["file_id"])
            if isinstance(saved, dict):
                _merge_index(saved)
                _state["loaded_from_pin"] = True
    except Exception as e:
        _state["last_error"] = f"load_pin: {e}"


async def _save_pinned_index(token: str) -> None:
    try:
        clean_map = {
            show: [i for i in ids if i not in DEAD_MESSAGE_IDS]
            for show, ids in clock.SHOW_EPISODES.items()
        }
        sent = await asyncio.to_thread(_tg_upload_index_sync, token, clean_map)
        msg_id = (sent.get("result") or {}).get("message_id")
        if msg_id:
            await asyncio.to_thread(
                _tg_call_sync,
                token,
                "pinChatMessage",
                {"chat_id": VAULT_ID, "message_id": msg_id, "disable_notification": "true"},
                20,
            )
            _state["last_saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    except urllib.error.HTTPError as he:
        if he.code == 429:
            try:
                err_body = json.loads(he.read().decode("utf-8"))
                wait = int((err_body.get("parameters") or {}).get("retry_after", 30))
                await asyncio.sleep(wait + 2)
            except Exception:
                await asyncio.sleep(30)
        _state["last_error"] = f"save_pin_http_{he.code}"
    except Exception as e:
        _state["last_error"] = f"save_pin: {e}"


async def _poll_loop() -> None:
    tokens = get_bot_tokens()
    if not tokens:
        _state["last_error"] = "No BOT_TOKENS configured"
        return

    # Use the last bot token for lightweight polling so Bot #1 stays dedicated to streams
    token = tokens[-1]
    _state["running"] = True

    await _load_pinned_index(token)

    offset = 0
    dirty = False
    last_change_ts = 0.0

    while True:
        try:
            params = {
                "timeout": 25,
                "allowed_updates": json.dumps(["channel_post"]),
            }
            if offset:
                params["offset"] = offset

            res = await asyncio.to_thread(_tg_call_sync, token, "getUpdates", params, 35)
            updates = res.get("result") or []

            for upd in updates:
                offset = max(offset, upd["update_id"] + 1)
                post = upd.get("channel_post") or {}
                chat = post.get("chat") or {}
                if chat.get("id") != VAULT_ID:
                    continue

                # Ignore our own index file uploads
                caption = post.get("caption") or ""
                if INDEX_TAG in caption:
                    continue

                doc = post.get("document") or {}
                has_vid = bool(post.get("video") or (doc.get("mime_type") or "").startswith("video/"))
                if not has_vid:
                    continue

                match_text = f"{caption} {doc.get('file_name', '')}"
                show_name = _match_show(match_text)
                msg_id = post.get("message_id")

                if show_name and msg_id and msg_id not in DEAD_MESSAGE_IDS and msg_id not in clock.SHOW_EPISODES[show_name]:
                    clock.SHOW_EPISODES[show_name].append(msg_id)
                    clock.SHOW_EPISODES[show_name].sort()
                    dirty = True
                    last_change_ts = time.monotonic()
                    _state["added_this_session"] += 1
                    _state["last_added"] = {"show": show_name, "message_id": msg_id}

            if dirty and (time.monotonic() - last_change_ts) >= DEBOUNCE_SECONDS:
                dirty = False
                await _save_pinned_index(token)

        except asyncio.CancelledError:
            _state["running"] = False
            raise
        except urllib.error.HTTPError as he:
            if he.code == 429:
                await asyncio.sleep(30)
            else:
                _state["last_error"] = f"poll_http_{he.code}"
                await asyncio.sleep(10)
        except Exception as e:
            _state["last_error"] = f"poll: {e}"
            await asyncio.sleep(10)


def start_indexer() -> None:
    global _indexer_task
    if _indexer_task is None or _indexer_task.done():
        _indexer_task = asyncio.create_task(_poll_loop())


async def stop_indexer() -> None:
    global _indexer_task
    if _indexer_task and not _indexer_task.done():
        _indexer_task.cancel()
        try:
            await _indexer_task
        except asyncio.CancelledError:
            pass
    _indexer_task = None


@router.get("/status")
async def indexer_status():
    return {
        **_state,
        "episode_counts": {show: len(ids) for show, ids in clock.SHOW_EPISODES.items()},
    }
