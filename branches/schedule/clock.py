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

# Central episode library — Vault (-1003914231550) message_ids per show (18/18 linked)
SHOW_EPISODES: Dict[str, List[int]] = {
    # Channel 1 — Toon Classic
    "Ben 10": [1869, 1870, 1871, 1872, 1873],
    "Oggy and the Cockroaches": [4136, 4137, 4138, 4139, 4140],
    "Tom and Jerry": [3163, 3164, 3165, 3166, 3288],
    "Scooby-Doo": [3785, 3786, 3787, 3788, 3789],
    "Zig & Sharko": [3575, 3576, 3577, 3578, 3579],
    "Courage the Cowardly Dog": [3344, 3345, 3346, 3347, 3769],
    # Channel 2 — Toon Mix
    "Doraemon": [3382, 3383, 3384, 3385, 3500],
    "Shaun the Sheep": [2868, 2869, 2870, 2871, 2872],
    "Pink Panther": list(range(4730, 4863)),
    "Haddi Mera Buddy": [4394, 4395, 4396, 4397, 4398],
    "Monster Kid": [3818, 3819, 3820, 3821, 3822],
    "Beyblade": [4724, 4725, 4726],
    # Channel 3 — Anime Retro
    "Shin-chan": [600, 2526, 2527, 2528, 2529, 2530],
    "Perman": [3154, 3155, 3156, 3157, 3158],
    "Ninja Hattori": [3154, 3155],
    "Luckyman": [3874, 3875, 3876, 3877, 3878],
    "Kiteretsu": [3684, 3685, 3697, 3703, 3742],
    "Pokémon": [4863, 4864, 4865, 4866, 4867, 4868, 4869, 4870, 4871, 4872, 4873, 4874, 4875, 4876, 4877, 4878, 4879, 4880, 4881, 4882, 4883, 4884, 4885, 4886, 4887, 4888, 4889, 4890, 4891, 4892, 4893, 4894, 4895, 4896, 4897, 4898, 4899, 4900, 4901, 4902, 4903, 4904, 4905, 4906, 4907, 4908, 4909, 4910, 4911, 4912, 4913, 4914, 4915, 4916, 4917, 4918, 4919, 4920, 4921, 4922, 4923, 4924, 4925, 4926, 4927, 4928, 4929, 4930, 4931, 4932, 4933, 4934, 4935, 4936, 4937, 4938, 4939, 4940, 4941, 4942, 4943, 4944, 4945, 4946, 4947, 4948, 4949, 4950, 4951, 4952, 4953, 4954, 4955, 4956, 4957, 4958, 4959, 4960, 4961, 4962, 4963, 4964, 4965, 4966, 4967, 4968, 4969, 4970, 4971, 4972, 4973, 4974, 4975, 4976, 4977, 4978, 4979, 4980, 4981, 4982, 4983, 4984, 4985, 4986, 4987, 4988, 4989, 4990, 4991, 4992, 4993, 4994, 4995, 4996, 4997, 4998, 4999, 5000, 5001, 5002, 5003, 5004, 5005, 5006, 5007, 5008, 5009, 5010, 5011, 5012, 5013, 5014, 5015, 5016, 5017, 5018, 5019, 5020, 5021, 5022, 5023, 5024, 5025, 5026, 5027, 5028, 5029, 5030, 5031, 5032, 5033, 5034, 5035, 5036, 5037, 5038, 5039, 5040, 5041, 5042, 5043, 5044, 5045, 5046, 5047, 5048, 5049, 5050, 5051, 5052, 5053, 5054, 5055, 5056, 5057, 5058, 5059, 5060, 5061, 5062, 5063, 5064, 5065, 5066, 5067, 5068, 5069, 5070, 5071, 5072, 5073, 5074, 5075, 5076, 5077, 5078, 5079, 5080, 5081, 5082, 5083, 5084, 5085, 5086, 5087, 5088, 5089, 5090, 5091, 5092, 5093, 5094, 5095, 5096, 5097, 5098, 5099, 5100, 5101, 5102, 5103, 5104, 5105, 5106, 5107, 5108, 5109, 5110, 5111, 5112, 5113, 5114, 5115, 5116, 5117, 5118, 5119, 5120, 5121, 5122, 5123, 5124, 5125, 5126, 5127, 5128, 5129, 5130, 5131, 5132, 5133, 5134, 5135, 5136, 5137, 5138, 5139, 5140, 5141, 5142, 5143, 5144, 5145, 5146, 5147, 5148, 5149, 5150, 5151, 5152, 5153, 5154, 5155, 5156, 5157, 5158, 5159, 5160, 5161, 5162, 5163, 5164, 5165, 5166, 5167, 5168, 5169, 5170, 5171, 5172, 5173, 5175, 5176, 5177, 5178, 5179, 5180, 5181, 5182, 5183, 5184, 5185, 5186, 5187, 5188, 5189, 5190, 5191, 5192, 5193, 5194, 5195, 5196, 5197, 5198, 5199, 5200, 5201, 5202, 5203, 5204, 5205, 5206, 5207, 5208, 5209, 5210, 5211, 5212, 5213, 5214, 5215, 5216, 5217, 5218, 5219, 5220, 5221, 5222, 5223, 5224, 5225, 5226, 5227, 5228, 5229, 5230, 5231, 5232, 5233, 5234, 5235, 5236, 5237, 5238, 5239, 5240, 5241, 5242, 5243, 5244, 5245, 5246, 5247, 5248, 5249, 5250, 5251, 5252, 5253, 5254, 5255, 5256, 5257, 5258, 5259, 5260, 5261, 5262],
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
