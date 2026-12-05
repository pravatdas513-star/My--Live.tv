"""
BRANCH: schedule
Master 24-Hour IST Broadcast Clock for Channels 1, 2, and 3.
Returns the exact live show, episode message_id, seek second, intermission state, and ad status.
"""
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException
from branches.config.settings import SHOW_INTERMISSION_SECONDS

router = APIRouter(prefix="/api/schedule", tags=["schedule"])

IST = timezone(timedelta(hours=5, minutes=30))
VAULT_ID = -1003914231550
DEAD_IDS = {4713}

# Blank ads pool for now — add Vault ad video message_ids later
ADS: Dict[str, Any] = {
    "vault_id": VAULT_ID,
    "message_ids": [],
}

# Central episode library — Vault (-1003914231550) message_ids per show (18/18 linked)
SHOW_EPISODES: Dict[str, List[int]] = {
    # Channel 1 — Toon Classic
    "Ben 10": [1869, 1870, 1871, 1872, 1873],
    "Oggy and the Cockroaches": [4136, 4137, 4138, 4139, 4140, 4141, 4142, 4143, 4144, 4145],
    "Tom and Jerry": [3163, 3164, 3165, 3166, 3288, 3289, 3290, 3291, 3292, 3293],
    "Scooby-Doo": [3785, 3786, 3787, 3788, 3789, 3790, 3791, 3792, 3793, 3794],
    "Zig & Sharko": [3575, 3576, 3577, 3578, 3579, 3580, 3581, 3582, 3583, 3584],
    "Courage the Cowardly Dog": [3344, 3345, 3346, 3347, 3769, 3770, 3771, 3772, 3773, 3774],
    # Channel 2 — Toon Mix
    "Doraemon": [
        3382, 3383, 3384, 3385, 3500,
        3501, 3502, 3503, 3504, 3505, 3506, 3507, 3508, 3509, 3510,
        3511, 3512, 3513, 3514, 3515, 3516, 3517, 3518, 3519, 3520,
    ],
    "Shaun the Sheep": [2868, 2869, 2870, 2871, 2872, 2873, 2874, 2875, 2876, 2877],
    "Pink Panther": [i for i in range(4730, 4863) if i not in DEAD_IDS],
    "Haddi Mera Buddy": [4394, 4395, 4396, 4397, 4398, 4399, 4400, 4401, 4402, 4403],
    "Monster Kid": [3818, 3819, 3820, 3821, 3822, 3823, 3824, 3825, 3826, 3827],
    "Beyblade": [4724, 4725, 4726, 4727, 4728, 4729],
    # Channel 3 — Anime Retro
    "Shin-chan": [600, 2526, 2527, 2528, 2529, 2530, 2531, 2532, 2533, 2534],
    "Perman": [3154, 3155, 3156, 3157, 3158, 3159, 3160, 3161, 3162],
    "Ninja Hattori": [3154, 3155, 3156, 3157, 3158, 3159, 3160],
    "Luckyman": [3874, 3875, 3876, 3877, 3878, 3879, 3880, 3881, 3882, 3883],
    "Kiteretsu": [3684, 3685, 3697, 3703, 3742, 3743, 3744, 3745, 3746, 3747],
    "Pokémon": [i for i in range(4863, 5263) if i not in DEAD_IDS],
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

    slot_start_sec = _to_minutes(active_slot["start"]) * 60
    slot_end_sec = _to_minutes(active_slot["end"]) * 60
    now_sec = current_min * 60 + now.second
    elapsed_in_slot = max(0, now_sec - slot_start_sec)
    remaining_in_slot = max(0, slot_end_sec - now_sec)

    is_intermission = 0 < remaining_in_slot <= SHOW_INTERMISSION_SECONDS
    intermission_remaining = remaining_in_slot if is_intermission else 0

    episode_duration_sec = 22 * 60
    episode_index = elapsed_in_slot // episode_duration_sec
    seek_seconds = elapsed_in_slot % episode_duration_sec

    raw_ids: List[int] = active_slot.get("message_ids") or SHOW_EPISODES.get(active_slot["show"], [])
    msg_ids = [i for i in raw_ids if i not in DEAD_IDS]
    current_msg_id = msg_ids[episode_index % len(msg_ids)] if msg_ids else None

    next_raw_ids: List[int] = next_slot.get("message_ids") or SHOW_EPISODES.get(next_slot["show"], [])
    next_msg_ids = [i for i in next_raw_ids if i not in DEAD_IDS]
    next_msg_id = next_msg_ids[0] if next_msg_ids else None

    ad_ids: List[int] = ch.get("ads") or ADS.get("message_ids", [])

    return {
        "channel_id": channel_id,
        "channel_name": ch["name"],
        "status": "intermission" if is_intermission else "live",
        "is_intermission": is_intermission,
        "intermission_seconds": SHOW_INTERMISSION_SECONDS,
        "intermission_remaining_seconds": intermission_remaining,
        "show": active_slot["show"],
        "slot_start": active_slot["start"],
        "slot_end": active_slot["end"],
        "next_show": next_slot["show"],
        "next_message_id": next_msg_id,
        "vault_id": active_slot["vault_id"],
        "message_id": current_msg_id,
        "episodes": msg_ids,
        "episode_index": episode_index % len(msg_ids) if msg_ids else 0,
        "seek_seconds": seek_seconds,
        "ads_enabled": bool(ad_ids),
        "ads_count": len(ad_ids),
        "ist_time": now.strftime("%H:%M:%S IST"),
    }


@router.get("/now")
async def get_all_channels_now():
    return {
        "ist_time": _now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "intermission_seconds": SHOW_INTERMISSION_SECONDS,
        "channels": {ch_id: get_live_state(ch_id) for ch_id in CHANNELS},
    }


@router.get("/now/{channel_id}")
async def get_channel_now(channel_id: int):
    return get_live_state(channel_id)


@router.get("/guide")
async def get_full_guide():
    return {
        "ist_time": _now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "intermission_seconds": SHOW_INTERMISSION_SECONDS,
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
