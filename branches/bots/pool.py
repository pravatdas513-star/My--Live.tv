"""
BRANCH: bots
Dynamic Bot Pool with Least-Connections load balancing and FLOOD_WAIT cooldowns.
Automatically adapts to however many tokens exist in Render's BOT_TOKENS variable.
"""
import time
from typing import Dict, Optional
from fastapi import APIRouter
from branches.config.settings import (
    get_bot_tokens,
    get_vault_ids,
    CONFIG_VERSION,
    MAX_SLOTS_PER_BOT,
)

router = APIRouter(prefix="/api/bots", tags=["bots"])


class BotPoolManager:
    def __init__(self):
        self._active_counts: Dict[int, int] = {}
        self._cooldown_until: Dict[int, float] = {}
        self._viewer_to_bot: Dict[str, int] = {}

    def _tokens(self):
        return get_bot_tokens()

    def assign_bot(self, viewer_id: str) -> Optional[Dict]:
        """
        Least-Connections assignment:
        - Spreads simultaneous hits across Bot #1, Bot #2, Bot #3...
        - Skips bots currently in FLOOD_WAIT cooldown.
        """
        tokens = self._tokens()
        if not tokens:
            return None

        # Already assigned?
        if viewer_id in self._viewer_to_bot:
            idx = self._viewer_to_bot[viewer_id]
            if idx < len(tokens):
                return {"bot_index": idx, "bot_token": tokens[idx]}

        now = time.time()
        best_idx = None
        best_load = 10**9

        for idx in range(len(tokens)):
            if self._cooldown_until.get(idx, 0) > now:
                continue
            load = self._active_counts.get(idx, 0)
            if load < best_load:
                best_load = load
                best_idx = idx

        # Fallback if all bots are in cooldown: pick the one expiring soonest
        if best_idx is None:
            best_idx = min(range(len(tokens)), key=lambda i: self._cooldown_until.get(i, 0))

        self._active_counts[best_idx] = self._active_counts.get(best_idx, 0) + 1
        self._viewer_to_bot[viewer_id] = best_idx
        return {"bot_index": best_idx, "bot_token": tokens[best_idx]}

    def release_bot(self, viewer_id: str) -> None:
        idx = self._viewer_to_bot.pop(viewer_id, None)
        if idx is not None:
            self._active_counts[idx] = max(0, self._active_counts.get(idx, 0) - 1)

    def mark_cooldown(self, bot_index: int, retry_after_seconds: int) -> None:
        self._cooldown_until[bot_index] = time.time() + max(5, retry_after_seconds)

    def is_pool_pressured(self) -> bool:
        """True when all bots have at least 1 active slot and average load is rising."""
        tokens = self._tokens()
        if not tokens:
            return False
        total_capacity = len(tokens) * MAX_SLOTS_PER_BOT
        total_used = sum(self._active_counts.values())
        return total_used >= max(1, int(total_capacity * 0.7))

    def stats(self) -> Dict:
        tokens = self._tokens()
        now = time.time()
        return {
            "config_version": CONFIG_VERSION,
            "total_bots": len(tokens),
            "max_slots_per_bot": MAX_SLOTS_PER_BOT,
            "active_bot_viewers": sum(self._active_counts.values()),
            "per_bot_load": {
                f"bot_{i+1}": {
                    "active": self._active_counts.get(i, 0),
                    "cooldown_sec": max(0, int(self._cooldown_until.get(i, 0) - now)),
                }
                for i in range(len(tokens))
            },
        }


bot_pool = BotPoolManager()


@router.get("/config")
async def get_client_config():
    """
    App checks this on startup. If config_version changed on Render,
    the app refreshes its local TDLib bot session automatically.
    """
    return {
        "config_version": CONFIG_VERSION,
        "vault_ids": get_vault_ids(),
        "total_bots_available": len(get_bot_tokens()),
    }


@router.get("/stats")
async def get_bot_stats():
    return bot_pool.stats()
