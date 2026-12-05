"""
BRANCH: config
Reads dynamic Render environment variables.
Add or remove tokens in TG_BOT_TOKENS anytime without touching code.
"""
import os
from typing import List
from dotenv import load_dotenv

load_dotenv()


def get_bot_tokens() -> List[str]:
    raw = os.getenv("TG_BOT_TOKENS") or os.getenv("BOT_TOKENS") or os.getenv("TG_BOT_TOKEN", "")
    return [t.strip() for t in raw.split(",") if t.strip()]


def get_vault_ids() -> List[int]:
    raw = os.getenv("TG_VAULT_IDS") or os.getenv("VAULT_IDS") or "-1003914231550"
    ids = []
    for item in raw.split(","):
        item = item.strip()
        if item:
            try:
                ids.append(int(item))
            except ValueError:
                pass
    return ids


CONFIG_VERSION: str = os.getenv("CONFIG_VERSION", "1")
MAX_CHAIN_HOPS: int = int(os.getenv("MAX_CHAIN_HOPS", "10"))
MAX_SLOTS_PER_BOT: int = int(os.getenv("MAX_SLOTS_PER_BOT", "10"))
SHOW_INTERMISSION_SECONDS: int = int(os.getenv("SHOW_INTERMISSION_SECONDS", "60"))
P2P_BUFFER_OVERLAP_SECONDS: int = int(os.getenv("P2P_BUFFER_OVERLAP_SECONDS", "20"))
P2P_CATCHUP_BURST_SECONDS: int = int(os.getenv("P2P_CATCHUP_BURST_SECONDS", "30"))
RENDER_EXTERNAL_URL: str = os.getenv("RENDER_EXTERNAL_URL", "http://localhost:8000")
