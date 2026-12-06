"""
BRANCH: indexer
Fully automated Vault sync (adds + deletes + quality deduplication) with zero FloodWait.
"""
import asyncio
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Set, Tuple
from fastapi import APIRouter

from branches.config.settings import get_bot_tokens
from branches.schedule import clock

router = APIRouter(prefix="/api/indexer", tags=["indexer"])

VAULT_ID = clock.VAULT_ID
INDEX_TAG = "#VAULT_INDEX"
DEBOUNCE_SECONDS = 15.0
SWEEP_INTERVAL_SECONDS = 1800
INITIAL_SWEEP_DELAY = 60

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

SHOW_TO_MOVIE_CHANNEL: Dict[str, int] = {
    "Ben 10": 1, "Oggy and the Cockroaches": 1, "Tom and Jerry": 1,
    "Scooby-Doo": 1, "Zig & Sharko": 1, "Courage the Cowardly Dog": 1,
    "Doraemon": 2, "Shaun the Sheep": 2, "Pink Panther": 2,
    "Haddi Mera Buddy": 2, "Monster Kid": 2, "Beyblade": 2,
    "Shin-chan": 3, "Perman": 3, "Ninja Hattori": 3,
    "Luckyman": 3, "Kiteretsu": 3, "Pokémon": 3,
}

_QUALITY_RE = re.compile(r"\b(2160p|4k|1080p|720p|480p|360p|240p)\b", re.IGNORECASE)
_NOISE_RE = re.compile(
    r"\b(2160p|4k|1080p|720p|480p|360p|240p|hd|fhd|uhd|sd|hq|lq|"
    r"x264|x265|h\.?264|h\.?265|hevc|av1|10bit|8bit|web-?dl|web-?rip|"
    r"bluray|blu-?ray|bdrip|hdrip|dvdrip|brrip|camrip|hdcam|"
    r"hindi|english|eng|japanese|jap|tamil|telugu|bengali|dual\s*audio|multi\s*audio|"
    r"esub|esubs|msub|msubs|subbed|dubbed|uncut|remastered|aac|ac3|dd5\.?1)\b",
    re.IGNORECASE,
)
_EXT_RE = re.compile(r"\.(mkv|mp4|avi|mov|webm|m4v|flv|ts)$", re.IGNORECASE)

_indexer_task: Optional[asyncio.Task] = None
_sweep_task: Optional[asyncio.Task] = None
_save_lock = asyncio.Lock()

_duplicate_ids: Set[int] = set()
_title_registry: Dict[str, Dict[str, Tuple[int, int]]] = {}

_state = {
    "running": False,
    "loaded_from_pin": False,
    "added_this_session": 0,
    "removed_this_session": 0,
    "deduped_this_session": 0,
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


def _quality_score(text: str) -> int:
    m = _QUALITY_RE.search(text or "")
    if not m:
        return 500
    return {"2160p": 2160, "4k": 2160, "1080p": 1080, "720p": 720, "480p": 480, "360p": 360, "240p": 240}.get(m.group(1).lower(), 500)


def _normalize_title(text: str, fallback_id: int) -> str:
    s = _EXT_RE.sub("", (text or "").strip().lower())
    s = re.sub(r"@[a-z0-9_]+", " ", s)
    s = _NOISE_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return f"__id_{fallback_id}" if len(s) < 4 else s


def _tg_call_sync(token: str, method: str, params: Optional[dict] = None, timeout: int = 35) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8") if params else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _tg_upload_index_sync(token: str, payload: dict) -> dict:
    b = "----OldTVsVaultIndexBoundary"
    jb = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    body = b"".join([
        f"--{b}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{VAULT_ID}\r\n".encode(),
        f"--{b}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{INDEX_TAG}\r\n".encode(),
        f"--{b}\r\nContent-Disposition: form-data; name=\"disable_notification\"\r\n\r\ntrue\r\n".encode(),
        f"--{b}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"vault_index.json\"\r\nContent-Type: application/json\r\n\r\n".encode() + jb + b"\r\n",
        f"--{b}--\r\n".encode(),
    ])
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendDocument", data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _tg_download_file_sync(token: str, file_id: str) -> Optional[dict]:
    info = _tg_call_sync(token, "getFile", {"file_id": file_id}, timeout=20)
    fp = (info.get("result") or {}).get("file_path")
    if not fp:
        return None
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token}/{fp}", timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _purge_excluded_ids() -> int:
    excluded = clock.DEAD_IDS | _duplicate_ids
    removed = 0
    for show, ids in clock.SHOW_EPISODES.items():
        cleaned = [i for i in ids if i not in excluded]
        removed += len(ids) - len(cleaned)
        clock.SHOW_EPISODES[show] = cleaned
    for ch_id, ids in clock.SUNDAY_MOVIES.items():
        cleaned = [i for i in ids if i not in excluded]
        removed += len(ids) - len(cleaned)
        clock.SUNDAY_MOVIES[ch_id] = cleaned
    return removed


def _merge_index(saved_data: dict) -> int:
    added = 0
    if "episodes" in saved_data and isinstance(saved_data["episodes"], dict):
        ep_map = saved_data.get("episodes") or {}
        movie_map = saved_data.get("movies") or {}
        dead_list = saved_data.get("dead_ids") or []
        dup_list = saved_data.get("duplicate_ids") or []
    else:
        ep_map, movie_map, dead_list, dup_list = saved_data, {}, [], []

    for d_id in dead_list:
        if isinstance(d_id, int):
            clock.DEAD_IDS.add(d_id)
    for dup_id in dup_list:
        if isinstance(dup_id, int):
            _duplicate_ids.add(dup_id)

    excluded = clock.DEAD_IDS | _duplicate_ids
    for show, ids in ep_map.items():
        if show not in clock.SHOW_EPISODES or not isinstance(ids, list):
            continue
        existing = set(clock.SHOW_EPISODES[show])
        new_ids = [int(i) for i in ids if isinstance(i, int) and i not in existing and i not in excluded]
        if new_ids:
            clock.SHOW_EPISODES[show].extend(new_ids)
            clock.SHOW_EPISODES[show].sort()
            added += len(new_ids)

    for ch_key, ids in movie_map.items():
        try:
            ch_id = int(ch_key)
        except (TypeError, ValueError):
            continue
        if ch_id not in clock.SUNDAY_MOVIES or not isinstance(ids, list):
            continue
        existing = set(clock.SUNDAY_MOVIES[ch_id])
        new_ids = [int(i) for i in ids if isinstance(i, int) and i not in existing and i not in excluded]
        if new_ids:
            clock.SUNDAY_MOVIES[ch_id].extend(new_ids)
            clock.SUNDAY_MOVIES[ch_id].sort()
            added += len(new_ids)

    _purge_excluded_ids()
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
            excluded = clock.DEAD_IDS | _duplicate_ids
            payload = {
                "episodes": {show: [i for i in ids if i not in excluded] for show, ids in clock.SHOW_EPISODES.items()},
                "movies": {str(ch): [i for i in ids if i not in excluded] for ch, ids in clock.SUNDAY_MOVIES.items()},
                "dead_ids": sorted(clock.DEAD_IDS),
                "duplicate_ids": sorted(_duplicate_ids),
            }
            sent = await asyncio.to_thread(_tg_upload_index_sync, token, payload)
            msg_id = (sent.get("result") or {}).get("message_id")
            if msg_id:
                await asyncio.to_thread(_tg_call_sync, token, "pinChatMessage", {"chat_id": VAULT_ID, "message_id": msg_id, "disable_notification": "true"}, 20)
                _state["last_saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        except urllib.error.HTTPError as he:
            if he.code == 429:
                await asyncio.sleep(30)
            _state["last_error"] = f"save_pin_http_{he.code}"
        except Exception as e:
            _state["last_error"] = f"save_pin: {e}"


def _register_or_dedupe(bucket: str, msg_id: int, match_text: str, target_list: List[int]) -> bool:
    norm = _normalize_title(match_text, msg_id)
    score = _quality_score(match_text)
    reg = _title_registry.setdefault(bucket, {})
    if norm in reg:
        old_id, old_score = reg[norm]
        if old_id == msg_id:
            return False
        if score > old_score:
            _duplicate_ids.add(old_id)
            if old_id in target_list:
                target_list.remove(old_id)
            if msg_id not in target_list:
                target_list.append(msg_id)
                target_list.sort()
            reg[norm] = (msg_id, score)
            _state["deduped_this_session"] += 1
            return True
        _duplicate_ids.add(msg_id)
        _state["deduped_this_session"] += 1
        return False

    reg[norm] = (msg_id, score)
    if msg_id not in target_list:
        target_list.append(msg_id)
        target_list.sort()
        return True
    return False


async def _run_sweep(token: str) -> None:
    api_id_raw = os.getenv("TG_API_ID") or os.getenv("API_ID") or ""
    api_hash = (os.getenv("TG_API_HASH") or os.getenv("API_HASH") or "").strip()
    if not api_id_raw.isdigit() or not api_hash:
        _state["last_error"] = "sweep_skipped: TG_API_ID/TG_API_HASH not set"
        return

    all_ids = sorted(
        {i for ids in clock.SHOW_EPISODES.values() for i in ids}
        | {i for ids in clock.SUNDAY_MOVIES.values() for i in ids}
    )
    if not all_ids:
        return

    from pyrogram import Client

    newly_dead: List[int] = []
    meta_map: Dict[int, str] = {}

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
        for idx in range(0, len(all_ids), 100):
            batch = all_ids[idx:idx + 100]
            msgs = await client.get_messages(VAULT_ID, batch)
            if not isinstance(msgs, list):
                msgs = [msgs]
            for expected_id, msg in zip(batch, msgs):
                if msg is None or getattr(msg, "empty", False) or not (msg.video or msg.document):
                    newly_dead.append(expected_id)
                else:
                    fname = (msg.video.file_name if msg.video else None) or (msg.document.file_name if msg.document else None) or ""
                    meta_map[expected_id] = f"{msg.caption or ''} {fname}"
            await asyncio.sleep(0.5)
    finally:
        try:
            await client.stop()
        except Exception:
            pass

    _state["last_sweep_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    changed = False

    if newly_dead:
        for d_id in newly_dead:
            clock.DEAD_IDS.add(d_id)
        _state["removed_this_session"] += len(newly_dead)
        _state["last_removed"] = newly_dead[:10]
        changed = True

    # Deduplicate episodes & Sunday movies by normalized title (keep highest quality)
    def dedupe_bucket(bucket: str, ids: List[int]) -> List[int]:
        nonlocal changed
        best: Dict[str, Tuple[int, int]] = {}
        for mid in ids:
            if mid in clock.DEAD_IDS:
                continue
            txt = meta_map.get(mid, "")
            norm = _normalize_title(txt, mid)
            score = _quality_score(txt)
            if norm not in best:
                best[norm] = (mid, score)
            else:
                prev_id, prev_score = best[norm]
                if score > prev_score:
                    _duplicate_ids.add(prev_id)
                    best[norm] = (mid, score)
                    _state["deduped_this_session"] += 1
                    changed = True
                else:
                    _duplicate_ids.add(mid)
                    _state["deduped_this_session"] += 1
                    changed = True
        _title_registry[bucket] = best
        return sorted(v[0] for v in best.values())

    for show, ids in list(clock.SHOW_EPISODES.items()):
        clock.SHOW_EPISODES[show] = dedupe_bucket(f"ep:{show}", ids)
    for ch_id, ids in list(clock.SUNDAY_MOVIES.items()):
        clock.SUNDAY_MOVIES[ch_id] = dedupe_bucket(f"mv:{ch_id}", ids)

    if changed:
        _purge_excluded_ids()
        await _save_pinned_index(token)


async def _sweep_loop() -> None:
    tokens = get_bot_tokens()
    if not tokens:
        return
    token = tokens[-1]
    await asyncio.sleep(INITIAL_SWEEP_DELAY)
    while True:
        try:
            await _run_sweep(token)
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
            params = {"timeout": 25, "allowed_updates": json.dumps(["channel_post"])}
            if offset:
                params["offset"] = offset
            res = await asyncio.to_thread(_tg_call_sync, token, "getUpdates", params, 35)
            for upd in res.get("result") or []:
                offset = max(offset, upd["update_id"] + 1)
                post = upd.get("channel_post") or {}
                if (post.get("chat") or {}).get("id") != VAULT_ID:
                    continue
                caption = post.get("caption") or ""
                if INDEX_TAG in caption:
                    continue
                doc = post.get("document") or {}
                if not (post.get("video") or (doc.get("mime_type") or "").startswith("video/")):
                    continue

                match_text = f"{caption} {doc.get('file_name', '')}"
                show_name = _match_show(match_text)
                msg_id = post.get("message_id")
                if not msg_id or msg_id in clock.DEAD_IDS:
                    continue

                if _is_movie(match_text):
                    ch_id = SHOW_TO_MOVIE_CHANNEL.get(show_name, 2) if show_name else 2
                    if _register_or_dedupe(f"mv:{ch_id}", msg_id, match_text, clock.SUNDAY_MOVIES[ch_id]):
                        dirty = True
                        last_change_ts = time.monotonic()
                        _state["added_this_session"] += 1
                        _state["last_added"] = {"movie_channel": ch_id, "message_id": msg_id}
                elif show_name:
                    if _register_or_dedupe(f"ep:{show_name}", msg_id, match_text, clock.SHOW_EPISODES[show_name]):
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
            await asyncio.sleep(30 if he.code == 429 else 10)
            _state["last_error"] = f"poll_http_{he.code}"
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
        "duplicate_count": len(_duplicate_ids),
        "episode_counts": {show: len(ids) for show, ids in clock.SHOW_EPISODES.items()},
        "movie_counts": {str(ch): len(ids) for ch, ids in clock.SUNDAY_MOVIES.items()},
    }
