"""
BRANCH: schedule
Master IST Broadcast Clock (7:00 AM - 12:00 AM IST) for Channels 1, 2, and 3.
Returns the exact show, episode, Telegram message_id, and live seek second.
"""
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/schedule", tags=["schedule"])

IST = timezone(timedelta(hours=5, minutes=30))

# Placeholder 7:00 AM - 12:00 AM IST lineup (we will fill in your exact shows & message_ids next)
CHANNELS: Dict[int, Dict[str, Any]] = {
    1: {
        "name": "Channel 1 — Action & Mischief",
        "hours": "07:00 - 24:00 IST",
        "slots": [
            {"start": "07:00", "end": "10:00", "show": "Morning Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
            {"start": "10:00", "end": "14:00", "show": "Midday Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
            {"start": "14:00", "end": "18:00", "show": "Afternoon Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
            {"start": "18:00", "end": "24:00", "show": "Prime Time Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
        ],
    },
    2: {
        "name": "Channel 2 — Classic Anime Hub",
        "hours": "07:00 - 24:00 IST",
        "slots": [
            {"start": "07:00", "end": "10:00", "show": "Morning Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
            {"start": "10:00", "end": "14:00", "show": "Midday Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
            {"start": "14:00", "end": "18:00", "show": "Afternoon Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
            {"start": "18:00", "end": "24:00", "show": "Prime Time Slot (Pending)", "vault_id": -1004417381146, "message_ids": []},
        ],
    },
    3: {
        "name": "Channel 3 — Movies & Specials",
        "hours": "07:00 - 24:00 IST",
        "slots": [
            {"start": "07:00", "end": "12:00", "show": "Morning Movies (Pending)", "vault_id": -1003914231550, "message_ids": []},
            {"start": "12:00", "end": "18:00", "show": "Afternoon Movies (Pending)", "vault_id": -1003914231550, "message_ids": []},
            {"start": "18:00", "end": "24:00", "show": "Night Cinema (Pending)", "vault_id": -1003914231550, "message_ids": []},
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

    # Off-air window: 12:00 AM - 7:00 AM IST
    if current_min < 7 * 60:
        return {
            "channel_id": channel_id,
            "channel_name": CHANNELS[channel_id]["name"],
            "status": "off_air",
            "message": "Broadcasting resumes at 7:00 AM IST",
            "ist_time": now.strftime("%H:%M:%S IST"),
        }

    ch = CHANNELS[channel_id]
    active_slot = ch["slots"][0]
    for slot in ch["slots"]:
        if _to_minutes(slot["start"]) <= current_min < _to_minutes(slot["end"]):
            active_slot = slot
            break

    # Calculate exact live seek position inside the current 22-minute episode cycle
    slot_start_sec = _to_minutes(active_slot["start"]) * 60
    now_sec = current_min * 60 + now.second
    elapsed_in_slot = max(0, now_sec - slot_start_sec)

    episode_duration_sec = 22 * 60
    episode_index = elapsed_in_slot // episode_duration_sec
    seek_seconds = elapsed_in_slot % episode_duration_sec

    msg_ids: List[int] = active_slot.get("message_ids", [])
    current_msg_id = msg_ids[episode_index % len(msg_ids)] if msg_ids else None

    return {
        "channel_id": channel_id,
        "channel_name": ch["name"],
        "status": "live",
        "show": active_slot["show"],
        "vault_id": active_slot["vault_id"],
        "message_id": current_msg_id,
        "seek_seconds": seek_seconds,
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
