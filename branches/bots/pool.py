import os
"""
BRANCH: bots
Strict Round-Robin Bot Pool (Bot 1 -> Bot 2 -> ... -> Bot N -> loop)
with an atomic FIFO lock and a hard cap of MAX_SLOTS_PER_BOT (10) users per bot.
"""
import threading
import time
from typing import Dict, Optional
from fastapi import APIRouter, HTTPException, Query
from branches.config.settings import (
    get_bot_tokens,
    get_vault_ids,
    CONFIG_VERSION,
    MAX_SLOTS_PER_BOT,
)

router = APIRouter(prefix="/api/bots", tags=["bots"])


class BotPoolManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._active_counts: Dict[int, int] = {}
        self._cooldown_until: Dict[int, float] = {}
        self._viewer_to_bot: Dict[str, int] = {}
        self._next_idx: int = 0

    def _tokens(self):
        return get_bot_tokens()

    def assign_bot(self, viewer_id: str) -> Optional[Dict]:
        """
        Thread-safe, strict Round-Robin assignment:
        - Atomic lock ensures simultaneous joins are served strictly one-by-one.
        - User 1 -> Bot 1, User 2 -> Bot 2, ..., User 10 -> Bot 10, User 11 -> Bot 1...
        - Hard cap: no bot ever exceeds MAX_SLOTS_PER_BOT (10).
        - Returns None if every bot is full (10/10).
        """
        with self._lock:
            tokens = self._tokens()
            if not tokens:
                return None

            # Return existing assignment if this viewer already has a slot
            if viewer_id in self._viewer_to_bot:
                idx = self._viewer_to_bot[viewer_id]
                if idx < len(tokens):
                    return {"bot_index": idx, "bot_number": idx + 1, "bot_token": tokens[idx]}

            now = time.time()
            total_bots = len(tokens)
            chosen_idx = None

            for step in range(total_bots):
                idx = (self._next_idx + step) % total_bots
                if self._cooldown_until.get(idx, 0) > now:
                    continue
                if self._active_counts.get(idx, 0) < MAX_SLOTS_PER_BOT:
                    chosen_idx = idx
                    break

            # All bots are at hard cap (10/10) or in cooldown
            if chosen_idx is None:
                return None

            self._active_counts[chosen_idx] = self._active_counts.get(chosen_idx, 0) + 1
            self._viewer_to_bot[viewer_id] = chosen_idx
            self._next_idx = (chosen_idx + 1) % total_bots
            return {
                "bot_index": chosen_idx,
                "bot_number": chosen_idx + 1,
                "bot_token": tokens[chosen_idx],
            }

    def release_bot(self, viewer_id: str) -> None:
        with self._lock:
            idx = self._viewer_to_bot.pop(viewer_id, None)
            if idx is not None:
                self._active_counts[idx] = max(0, self._active_counts.get(idx, 0) - 1)

    def mark_cooldown(self, bot_index: int, retry_after_seconds: int) -> None:
        with self._lock:
            self._cooldown_until[bot_index] = time.time() + max(5, retry_after_seconds)

    def is_pool_pressured(self) -> bool:
        with self._lock:
            tokens = self._tokens()
            if not tokens:
                return False
            total_capacity = len(tokens) * MAX_SLOTS_PER_BOT
            total_used = sum(self._active_counts.values())
            return total_used >= max(1, int(total_capacity * 0.7))

    def stats(self) -> Dict:
        with self._lock:
            tokens = self._tokens()
            now = time.time()
            return {
                "config_version": CONFIG_VERSION,
                "total_bots": len(tokens),
                "max_slots_per_bot": MAX_SLOTS_PER_BOT,
                "total_capacity": len(tokens) * MAX_SLOTS_PER_BOT,
                "active_bot_viewers": sum(self._active_counts.values()),
                "next_bot_in_line": (self._next_idx % len(tokens)) + 1 if tokens else 0,
                "per_bot_load": {
                    f"bot_{i+1}": {
                        "active": self._active_counts.get(i, 0),
                        "limit": MAX_SLOTS_PER_BOT,
                        "cooldown_sec": max(0, int(self._cooldown_until.get(i, 0) - now)),
                    }
                    for i in range(len(tokens))
                },
            }


bot_pool = BotPoolManager()


@router.get("/assign")
async def assign_bot_endpoint(viewer_id: str = Query(..., min_length=3)):
    """
    Assigns a bot token in strict round-robin order (Bot 1 -> Bot 10 -> loop).
    Enforces an atomic FIFO lock and a hard cap of 10 users per bot.
    """
    assigned = bot_pool.assign_bot(viewer_id)
    if assigned is None:
        raise HTTPException(
            status_code=503,
            detail="All bots are currently at full capacity (10 users per bot). Please try again shortly.",
        )
    raw_api_id = (os.getenv("TG_API_ID") or "0").strip()
    tg_api_id = int(raw_api_id) if raw_api_id.isdigit() else 0
    tg_api_hash = (os.getenv("TG_API_HASH") or "").strip()
    return {
        "bot_number": assigned["bot_number"],
        "bot_token": assigned["bot_token"],
        "tg_api_id": tg_api_id,
        "tg_api_hash": tg_api_hash,
        "max_slots_per_bot": MAX_SLOTS_PER_BOT,
    }


@router.post("/release")
async def release_bot_endpoint(viewer_id: str = Query(..., min_length=3)):
    bot_pool.release_bot(viewer_id)
    return {"released": True, "viewer_id": viewer_id}


@router.get("/config")
async def get_client_config():
    return {
        "config_version": CONFIG_VERSION,
        "vault_ids": get_vault_ids(),
        "total_bots_available": len(get_bot_tokens()),
        "max_slots_per_bot": MAX_SLOTS_PER_BOT,
    }


@router.get("/stats")
async def get_bot_stats():
    return bot_pool.stats()
