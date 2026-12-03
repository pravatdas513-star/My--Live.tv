"""
BRANCH: schedule
Master 24-Hour IST Broadcast Clock for Channels 1, 2, and 3.
Returns the exact live show, episode message_id, seek second, and ad status.
"""
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/schedule", tags=["schedule"])

IST = timezone(timedelta(hours=5, minutes=30))
VAULT_ID = -1003914231550

# Blank ads pool for now — add Vault ad video message_ids later
ADS: Dict[str, Any] = {
    "vault_id": VAULT_ID,
    "message_ids": [],
}

# Central episode library — add Vault message_ids once per show
SHOW_EPISODES: Dict[str, List[int]] = {
    # Channel 1 — Toon Classic
    "Ben 10": [],
    "Oggy and the Cockroaches": [],
    "Tom and Jerry": [],
    "Scooby-Doo": [],
    "Zig & Sharko": [],
    "Courage the Cowardly Dog": [],
    # Channel 2 — Toon Mix
    "Doraemon": [],
    "Shaun the Sheep": [],
    "Pink Panther": [],
    "Haddi Mera Buddy": [],
    "Monster Kid": [],
    "Beyblade": [],
    # Channel 3 — Anime Retro
    "Shin-chan": [],
    "Perman": [],
    "Ninja Hattori": [],
    "Luckyman": [],
    "Kiteretsu": [],
    "Pokémon": [],
}

CHANNELS: Dict[int, Dict[str, Any]] = {
    1: {
        "name": "Toon Classic",
        "hours": "00:00 - 24:00 IST",
        "vault_id": VAULT_ID,
        "ads": [],
        "slots": [
            {"start": "00:00", "end": "00:30", "show": "Courage the Cowardly Dog", "vault_id": VAULT_ID},
            {"start": "00:30", "end": "02:30", "show": "Scooby-Doo", "vault_id": VAULT_ID},
            {"start": "02:30", "end": "04:00", "show": "Courage the Cowardly Dog", "vault_id": VAULT_ID},
            {"start": "04:00", "end": "06:00", "show": "Tom and Jerry", "vault_id": VAULT_ID},
            {"start": "06:00", "end": "07:30", "show": "Tom and Jerry", "vault_id": VAULT_ID},
            {"start": "07:30", "end": "09:00", "show": "Zig & Sharko", "vault_id": VAULT_ID},
            {"start": "09:00", "end": "11:00", "show": "Oggy and the Cockroaches", "vault_id": VAULT_ID},
            {"start": "11:00", "end": "13:00", "show": "Scooby-Doo", "vault_id": VAULT_ID},
            {"start": "13:00", "end": "14:30", "show": "Tom and Jerry", "vault_id": VAULT_ID},
            {"start": "14:30", "end": "16:00", "show": "Oggy and the Cockroaches", "vault_id": VAULT_ID},
            {"start": "16:00", "end": "18:00", "show": "Ben 10", "vault_id": VAULT_ID},
            {"start": "18:00", "end": "19:00", "show": "Oggy and the Cockroaches", "vault_id": VAULT_ID},
            {"start": "19:00", "end": "20:00", "show": "Zig & Sharko", "vault_id": VAULT_ID},
            {"start": "20:00", "end": "21:00", "show": "Tom and Jerry", "vault_id": VAULT_ID},
            {"start": "21:00", "end": "22:30", "show": "Ben 10", "vault_id": VAULT_ID},
            {"start": "22:30", "end": "24:00", "show": "Courage the Cowardly Dog", "vault_id": VAULT_ID},
        ],
    },
    2: {
        "name": "Toon Mix",
        "hours": "00:00 - 24:00 IST",
        "vault_id": VAULT_ID,
        "ads": [],
        "slots": [
            {"start": "00:00", "end": "00:30", "show": "Monster Kid", "vault_id": VAULT_ID},
            {"start": "00:30", "end": "02:30", "show": "Haddi Mera Buddy", "vault_id": VAULT_ID},
            {"start": "02:30", "end": "04:00", "show": "Beyblade", "vault_id": VAULT_ID},
            {"start": "04:00", "end": "06:00", "show": "Pink Panther", "vault_id": VAULT_ID},
            {"start": "06:00", "end": "07:30", "show": "Pink Panther", "vault_id": VAULT_ID},
            {"start": "07:30", "end": "09:00", "show": "Shaun the Sheep", "vault_id": VAULT_ID},
            {"start": "09:00", "end": "11:00", "show": "Doraemon", "vault_id": VAULT_ID},
            {"start": "11:00", "end": "13:00", "show": "Monster Kid", "vault_id": VAULT_ID},
            {"start": "13:00", "end": "14:30", "show": "Doraemon", "vault_id": VAULT_ID},
            {"start": "14:30", "end": "16:00", "show": "Haddi Mera Buddy", "vault_id": VAULT_ID},
            {"start": "16:00", "end": "18:00", "show": "Beyblade", "vault_id": VAULT_ID},
            {"start": "18:00", "end": "19:00", "show": "Doraemon", "vault_id": VAULT_ID},
            {"start": "19:00", "end": "20:00", "show": "Doraemon", "vault_id": VAULT_ID},
            {"start": "20:00", "end": "21:00", "show": "Haddi Mera Buddy", "vault_id": VAULT_ID},
            {"start": "21:00", "end": "21:30", "show": "Haddi Mera Buddy", "vault_id": VAULT_ID},
            {"start": "21:30", "end": "22:30", "show": "Shaun the Sheep", "vault_id": VAULT_ID},
            {"start": "22:30", "end": "24:00", "show": "Monster Kid", "vault_id": VAULT_ID},
        ],
    },
    3: {
        "name": "Anime Retro",
        "hours": "00:00 - 24:00 IST",
        "vault_id": VAULT_ID,
        "ads": [],
        "slots": [
            {"start": "00:00", "end": "00:30", "show": "Luckyman", "vault_id": VAULT_ID},
            {"start": "00:30", "end": "02:30", "show": "Pokémon", "vault_id": VAULT_ID},
            {"start": "02:30", "end": "04:00", "show": "Shin-chan", "vault_id": VAULT_ID},
            {"start": "04:00", "end": "06:00", "show": "Perman", "vault_id": VAULT_ID},
            {"start": "06:00", "end": "07:30", "show": "Ninja Hattori", "vault_id": VAULT_ID},
            {"start": "07:30", "end": "09:00", "show": "Perman", "vault_id": VAULT_ID},
            {"start": "09:00", "end": "11:00", "show": "Kiteretsu", "vault_id": VAULT_ID},
            {"start": "11:00", "end": "13:00", "show": "Luckyman", "vault_id": VAULT_ID},
            {"start": "13:00", "end": "14:30", "show": "Shin-chan", "vault_id": VAULT_ID},
            {"start": "14:30", "end": "16:00", "show": "Ninja Hattori", "vault_id": VAULT_ID},
            {"start": "16:00", "end": "18:00", "show": "Pokémon", "vault_id": VAULT_ID},
            {"start": "18:00", "end": "19:00", "show": "Shin-chan", "vault_id": VAULT_ID},
            {"start": "19:00", "end": "20:00", "show": "Shin-chan", "vault_id": VAULT_ID},
            {"start": "20:00", "end": "21:00", "show": "Perman", "vault_id": VAULT_ID},
            {"start": "21:00", "end": "22:30", "show": "Kiteretsu", "vault_id": VAULT_ID},
            {"start": "22:30", "end": "24:00", "show": "Luckyman", "vault_id": VAULT_ID},
        ],
    },
}


def _to_minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def _now_ist() -> datetime:
    return datetime.now(IST)


def get_live_state(channel_id: int) -> Dict[str, Any]:
    if channel_id not in CHANNELS:
        raise HTTPException(status_code=404, detail="Channel not found")

    now = _now_ist()
    current_min = now.hour * 60 + now.minute

    ch = CHANNELS[channel_id]
    slots = ch["slots"]
    active_idx = 0
    for idx, slot in enumerate(slots):
        if _to_minutes(slot["start"]) <= current_min < _to_minutes(slot["end"]):
            active_idx = idx
            break

    active_slot = slots[active_idx]
    next_slot = slots[(active_idx + 1) % len(slots)]

    # Calculate exact live seek position inside the current 22-minute episode cycle
    slot_start_sec = _to_minutes(active_slot["start"]) * 60
    now_sec = current_min * 60 + now.second
    elapsed_in_slot = max(0, now_sec - slot_start_sec)

    episode_duration_sec = 22 * 60
    episode_index = elapsed_in_slot // episode_duration_sec
    seek_seconds = elapsed_in_slot % episode_duration_sec

    msg_ids: List[int] = active_slot.get("message_ids") or SHOW_EPISODES.get(active_slot["show"], [])
    current_msg_id = msg_ids[episode_index % len(msg_ids)] if msg_ids else None

    ad_ids: List[int] = ch.get("ads") or ADS.get("message_ids", [])

    return {
        "channel_id": channel_id,
        "channel_name": ch["name"],
        "status": "live",
        "show": active_slot["show"],
        "slot_start": active_slot["start"],
        "slot_end": active_slot["end"],
        "next_show": next_slot["show"],
        "vault_id": active_slot["vault_id"],
        "message_id": current_msg_id,
        "seek_seconds": seek_seconds,
        "ads_enabled": bool(ad_ids),
        "ads_count": len(ad_ids),
        "ist_time": now.strftime("%H:%M:%S IST"),
    }


@router.get("/now")
async def get_all_channels_now():
    return {
        "ist_time": _now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "channels": {ch_id: get_live_state(ch_id) for ch_id in CHANNELS},
    }


@router.get("/now/{channel_id}")
async def get_channel_now(channel_id: int):
    return get_live_state(channel_id)


@router.get("/guide")
async def get_full_guide():
    return {
        "ist_time": _now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "ads_enabled": bool(ADS.get("message_ids")),
        "channels": {
            ch_id: {
                "name": ch["name"],
                "hours": ch["hours"],
                "ads_count": len(ch.get("ads") or ADS.get("message_ids", [])),
                "slots": [
                    {"start": s["start"], "end": s["end"], "show": s["show"]}
                    for s in ch["slots"]
                ],
            }
            for ch_id, ch in CHANNELS.items()
        },
    }
