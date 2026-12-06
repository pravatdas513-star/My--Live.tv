"""
BRANCH: indexer
Fully automated Vault sync (adds + deletes) with zero FloodWait.
- Catches new episodes & Sunday movies uploaded/forwarded to Vault in real time via Bot API.
- Periodically sweeps Vault via Pyrogram (100 IDs/batch, no_updates=True) to auto-detect
  and purge any deleted files from SHOW_EPISODES and SUNDAY_MOVIES.
- Persists episodes, movies, and dead_ids in one pinned vault_index.json inside Vault
  so all changes survive Render restarts at $0 database cost.
"""
import asyncio
import json
import os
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
SWEEP_INTERVAL_SECONDS = 1800  # Check for deleted files every 30 minutes
INITIAL_SWEEP_DELAY = 60       # First delete-check 60s after boot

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

# Maps show name -> Sunday movie channel pool (1=Toon Classic, 2=Toon Mix, 3=Anime Retro)
SHOW_TO_MOVIE_CHANNEL: Dict[str, int] = {
    "Ben 10": 1,
    "Oggy and the Cockroaches": 1,
    "Tom and Jerry": 1,
    "Scooby-Doo": 1,
    "Zig & Sharko": 1,
    "Courage the Cowardly Dog": 1,
    "Doraemon": 2,
    "Shaun the Sheep": 2,
    "Pink Panther": 2,
    "Haddi Mera Buddy": 2,
    "Monster Kid": 2,
    "Beyblade": 2,
    "Shin-chan": 3,
    "Perman": 3,
    "Ninja Hattori": 3,
    "Luckyman": 3,
    "Kiteretsu": 3,
    "Pokémon": 3,
}

_indexer_task: Optional[asyncio.Task] = None
_sweep_task: Optional[asyncio.Task] = None
_save_lock = asyncio.Lock()

_state = {
    "running": False,
    "loaded_from_pin": False,
    "added_this_session": 0,
    "removed_this_session": 0,
    "last_added": None,
    "last_removed": None,
    "last_sweep_at": None,
    "last_saved_at": None,
    "last_error": None,
}


def _match_show(text: str) -> Optional[str]:
    low = (text or "").lower()
    for show_name, keywords in SHOW_KEYWORDS.items():
        if any(k in low for k in keywords):
            return show_name
    return None


def _is_movie(text: str) -> bool:
    low = (text or "").lower()
    return any(k in low for k in ("movie", "film", "the movie"))


def _tg_call_sync(token: str, method: str, params: Optional[dict] = None, timeout: int = 35) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8") if params else None
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _tg_upload_index_sync(token: str, payload: dict) -> dict:
    boundary = "----OldTVsVaultIndexBoundary"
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


def _purge_dead_ids() -> int:
    removed = 0
    for show_name, ids in clock.SHOW_EPISODES.items():
        cleaned = [i for i in ids if i not in clock.DEAD_IDS]
        removed += len(ids) - len(cleaned)
        clock.SHOW_EPISODES[show_name] = cleaned
    for ch_id, ids in clock.SUNDAY_MOVIES.items():
        cleaned = [i for i in ids if i not in clock.DEAD_IDS]
        removed += len(ids) - len(cleaned)
        clock.SUNDAY_MOVIES[ch_id] = cleaned
    return removed


def _merge_index(saved_data: dict) -> int:
    added = 0

    # Support both new v2 format ({episodes, movies, dead_ids}) and old flat format ({show: [ids]})
    if "episodes" in saved_data and isinstance(saved_data["episodes"], dict):
        ep_map = saved_data.get("episodes") or {}
        movie_map = saved_data.get("movies") or {}
        dead_list = saved_data.get("dead_ids") or []
    else:
        ep_map = saved_data
        movie_map = {}
        dead_list = []

    for d_id in dead_list:
        if isinstance(d_id, int):
            clock.DEAD_IDS.add(d_id)

    for show_name, ids in ep_map.items():
        if show_name not in clock.SHOW_EPISODES or not isinstance(ids, list):
            continue
        existing = set(clock.SHOW_EPISODES[show_name])
        new_ids = [
            int(i) for i in ids
            if isinstance(i, int) and i not in existing and i not in clock.DEAD_IDS
        ]
        if new_ids:
            clock.SHOW_EPISODES[show_name].extend(new_ids)
            clock.SHOW_EPISODES[show_name].sort()
            added += len(new_ids)

    for ch_key, ids in movie_map.items():
        try:
            ch_id = int(ch_key)
        except (TypeError, ValueError):
            continue
        if ch_id not in clock.SUNDAY_MOVIES or not isinstance(ids, list):
            continue
        existing = set(clock.SUNDAY_MOVIES[ch_id])
        new_ids = [
            int(i) for i in ids
            if isinstance(i, int) and i not in existing and i not in clock.DEAD_IDS
        ]
        if new_ids:
            clock.SUNDAY_MOVIES[ch_id].extend(new_ids)
            clock.SUNDAY_MOVIES[ch_id].sort()
            added += len(new_ids)

    _purge_dead_ids()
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
    async with _save_lock:
        try:
            payload = {
                "episodes": {
                    show: [i for i in ids if i not in clock.DEAD_IDS]
                    for show, ids in clock.SHOW_EPISODES.items()
                },
                "movies": {
                    str(ch_id): [i for i in ids if i not in clock.DEAD_IDS]
                    for ch_id, ids in clock.SUNDAY_MOVIES.items()
                },
                "dead_ids": sorted(clock.DEAD_IDS),
            }
            sent = await asyncio.to_thread(_tg_upload_index_sync, token, payload)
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


async def _run_delete_sweep(token: str) -> int:
    api_id_raw = os.getenv("TG_API_ID") or os.getenv("API_ID") or ""
    api_hash = (os.getenv("TG_API_HASH") or os.getenv("API_HASH") or "").strip()
    if not api_id_raw.isdigit() or not api_hash:
        _state["last_error"] = "sweep_skipped: TG_API_ID/TG_API_HASH not set"
        return 0

    all_ids = sorted(
        {i for ids in clock.SHOW_EPISODES.values() for i in ids}
        | {i for ids in clock.SUNDAY_MOVIES.values() for i in ids}
    )
    if not all_ids:
        return 0

    from pyrogram import Client

    newly_dead: List[int] = []
    client = Client(
        name="oldtvs_auto_sync_sweep",
        api_id=int(api_id_raw),
        api_hash=api_hash,
        bot_token=token,
        in_memory=True,
        no_updates=True,
    )
    try:
        await client.start()
        batch_size = 100
        for idx in range(0, len(all_ids), batch_size):
            batch = all_ids[idx:idx + batch_size]
            msgs = await client.get_messages(VAULT_ID, batch)
            if not isinstance(msgs, list):
                msgs = [msgs]
            for expected_id, msg in zip(batch, msgs):
                if msg is None or getattr(msg, "empty", False) or not (msg.video or msg.document):
                    newly_dead.append(expected_id)
            await asyncio.sleep(0.5)
    finally:
        try:
            await client.stop()
        except Exception:
            pass

    _state["last_sweep_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())

    if newly_dead:
        for d_id in newly_dead:
            clock.DEAD_IDS.add(d_id)
        _purge_dead_ids()
        _state["removed_this_session"] += len(newly_dead)
        _state["last_removed"] = newly_dead[:10]
        await _save_pinned_index(token)

    return len(newly_dead)


async def _sweep_loop() -> None:
    tokens = get_bot_tokens()
    if not tokens:
        return
    token = tokens[-1]
    await asyncio.sleep(INITIAL_SWEEP_DELAY)
    while True:
        try:
            await _run_delete_sweep(token)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            _state["last_error"] = f"sweep: {e}"
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)


async def _poll_loop() -> None:
    tokens = get_bot_tokens()
    if not tokens:
        _state["last_error"] = "No BOT_TOKENS configured"
        return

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
                if not msg_id or msg_id in clock.DEAD_IDS:
                    continue

                if _is_movie(match_text):
                    ch_id = SHOW_TO_MOVIE_CHANNEL.get(show_name, 2) if show_name else 2
                    if msg_id not in clock.SUNDAY_MOVIES[ch_id]:
                        clock.SUNDAY_MOVIES[ch_id].append(msg_id)
                        clock.SUNDAY_MOVIES[ch_id].sort()
                        dirty = True
                        last_change_ts = time.monotonic()
                        _state["added_this_session"] += 1
                        _state["last_added"] = {"movie_channel": ch_id, "message_id": msg_id}
                elif show_name and msg_id not in clock.SHOW_EPISODES[show_name]:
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
    global _indexer_task, _sweep_task
    if _indexer_task is None or _indexer_task.done():
        _indexer_task = asyncio.create_task(_poll_loop())
    if _sweep_task is None or _sweep_task.done():
        _sweep_task = asyncio.create_task(_sweep_loop())


async def stop_indexer() -> None:
    global _indexer_task, _sweep_task
    for task in (_indexer_task, _sweep_task):
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
    _indexer_task = None
    _sweep_task = None


@router.get("/status")
async def indexer_status():
    return {
        **_state,
        "dead_count": len(clock.DEAD_IDS),
        "episode_counts": {show: len(ids) for show, ids in clock.SHOW_EPISODES.items()},
        "movie_counts": {str(ch): len(ids) for ch, ids in clock.SUNDAY_MOVIES.items()},
    }
