"""
BRANCH: p2p
Chain-based P2P router with:
- Strict Chain formation (Bot -> P1 -> P2 -> P3 -> ... up to MAX_CHAIN_HOPS)
- Role Check (can_peer / can_seed)
- Auto-Heal when any node leaves (stitches child directly to grandparent + catch-up burst)
- Connection-Based Placement (strong Wi-Fi/5G near front, weak 4G at tail, 8s slow threshold + 30s swap cooldown)
- File-tagged (msg_id + byte_offset) handoff with 20s buffer overlap and 60s show intermission support
"""
from dataclasses import dataclass, field
import threading
import time
from typing import Dict, List, Optional, Tuple
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from branches.bots.pool import bot_pool
from branches.config.settings import (
    MAX_CHAIN_HOPS,
    SHOW_INTERMISSION_SECONDS,
    P2P_BUFFER_OVERLAP_SECONDS,
    P2P_CATCHUP_BURST_SECONDS,
)

router = APIRouter(prefix="/api/p2p", tags=["p2p"])

STRONG_UPLOAD_KBPS = 2500
SLOW_UPLOAD_KBPS = 1500
SLOW_SUSTAIN_SECONDS = 8.0
SWAP_COOLDOWN_SECONDS = 30.0


@dataclass
class PeerNode:
    viewer_id: str
    channel_id: str
    chain_id: str
    can_peer: bool = True
    can_seed: bool = True
    upload_kbps: int = 3000
    is_wifi: bool = True
    uses_bot: bool = False
    bot_number: Optional[int] = None
    bot_token: Optional[str] = None
    current_msg_id: Optional[int] = None
    last_byte_offset: int = 0
    last_swap_ts: float = 0.0
    low_speed_since: Optional[float] = None
    joined_at: float = field(default_factory=time.time)

    def is_strong(self) -> bool:
        return self.can_seed and (self.is_wifi or self.upload_kbps >= STRONG_UPLOAD_KBPS)


class JoinRequest(BaseModel):
    viewer_id: str
    channel_id: str
    can_peer: bool = True
    can_seed: bool = True
    upload_kbps: int = 3000
    is_wifi: bool = True
    msg_id: Optional[int] = None
    byte_offset: int = 0


class LeaveRequest(BaseModel):
    viewer_id: str


class HealthRequest(BaseModel):
    viewer_id: str
    upload_kbps: int
    is_wifi: bool = True
    msg_id: Optional[int] = None
    byte_offset: Optional[int] = None


class TransitionRequest(BaseModel):
    viewer_id: str
    eof_msg_id: int
    next_msg_id: Optional[int] = None


class ChainManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._chains: Dict[str, List[PeerNode]] = {}
        self._channel_chains: Dict[str, List[str]] = {}
        self._viewer_map: Dict[str, Tuple[str, str]] = {}  # viewer_id -> (channel_id, chain_id)
        self._chain_transitions: Dict[str, Dict] = {}      # chain_id -> EOF / intermission state
        self._chain_seq: int = 0

    def _new_chain_id(self, channel_id: str) -> str:
        self._chain_seq += 1
        return f"ch{channel_id}_c{self._chain_seq}"

    def _remove_viewer_unlocked(self, viewer_id: str) -> Dict:
        loc = self._viewer_map.pop(viewer_id, None)
        if not loc:
            return {"removed": False}

        channel_id, chain_id = loc
        chain = self._chains.get(chain_id)
        if not chain:
            return {"removed": False}

        idx = next((i for i, n in enumerate(chain) if n.viewer_id == viewer_id), None)
        if idx is None:
            return {"removed": False}

        leaving = chain.pop(idx)
        if leaving.uses_bot:
            bot_pool.release_bot(leaving.viewer_id)

        # Chain is now empty -> clean up
        if not chain:
            self._chains.pop(chain_id, None)
            self._chain_transitions.pop(chain_id, None)
            if channel_id in self._channel_chains and chain_id in self._channel_chains[channel_id]:
                self._channel_chains[channel_id].remove(chain_id)
            return {"removed": True, "chain_closed": chain_id}

        # Auto-Heal: if the Bot root (index 0) left, promote the strongest remaining node to Bot root
        # and instruct it to burst-download ahead to cover any missed bytes until EOF.
        if idx == 0:
            best_pos = max(
                range(len(chain)),
                key=lambda i: (chain[i].can_seed, chain[i].is_wifi, chain[i].upload_kbps),
            )
            promoted = chain.pop(best_pos)
            assigned = bot_pool.assign_bot(promoted.viewer_id)
            if assigned:
                promoted.uses_bot = True
                promoted.bot_number = assigned["bot_number"]
                promoted.bot_token = assigned["bot_token"]
            chain.insert(0, promoted)
            return {
                "removed": True,
                "healed": True,
                "chain_id": chain_id,
                "promoted_root": promoted.viewer_id,
                "new_root_has_bot": promoted.uses_bot,
                "catchup_burst_seconds": P2P_CATCHUP_BURST_SECONDS,
                "buffer_overlap_seconds": P2P_BUFFER_OVERLAP_SECONDS,
                "resume_msg_id": promoted.current_msg_id or leaving.current_msg_id,
                "resume_byte_offset": promoted.last_byte_offset,
            }

        # Auto-Heal: middle node left -> child at `idx` connects directly to `chain[idx - 1]`
        # and requests a catch-up burst from its new parent.
        affected_child = chain[idx] if idx < len(chain) else None
        new_parent = chain[idx - 1] if affected_child else None
        return {
            "removed": True,
            "healed": affected_child is not None,
            "chain_id": chain_id,
            "affected_child": affected_child.viewer_id if affected_child else None,
            "new_parent": new_parent.viewer_id if new_parent else None,
            "catchup_burst_seconds": P2P_CATCHUP_BURST_SECONDS if affected_child else 0,
            "resume_msg_id": affected_child.current_msg_id if affected_child else None,
            "resume_byte_offset": affected_child.last_byte_offset if affected_child else 0,
        }

    def join(self, req: JoinRequest) -> Dict:
        with self._lock:
            # Leave previous channel/chain cleanly if switching
            if req.viewer_id in self._viewer_map:
                self._remove_viewer_unlocked(req.viewer_id)

            # 1. Try P2P Chain first if the user can peer
            if req.can_peer:
                candidate_chain_id = None
                for cid in self._channel_chains.get(req.channel_id, []):
                    chain = self._chains.get(cid, [])
                    if not chain or len(chain) >= MAX_CHAIN_HOPS:
                        continue
                    if any(node.can_seed for node in chain):
                        candidate_chain_id = cid
                        break

                if candidate_chain_id:
                    chain = self._chains[candidate_chain_id]
                    node = PeerNode(
                        viewer_id=req.viewer_id,
                        channel_id=req.channel_id,
                        chain_id=candidate_chain_id,
                        can_peer=req.can_peer,
                        can_seed=req.can_seed,
                        upload_kbps=req.upload_kbps,
                        is_wifi=req.is_wifi,
                        uses_bot=False,
                        current_msg_id=req.msg_id,
                        last_byte_offset=req.byte_offset,
                    )

                    # Connection-based placement:
                    # Strong seeders go ahead of weak/non-seeding tail nodes; weak nodes sit at the tail.
                    insert_idx = len(chain)
                    if node.is_strong():
                        for i in range(1, len(chain)):
                            if not chain[i].is_strong():
                                insert_idx = i
                                break
                    else:
                        while insert_idx > 1 and not chain[insert_idx - 1].can_seed:
                            insert_idx -= 1

                    chain.insert(insert_idx, node)
                    self._viewer_map[req.viewer_id] = (req.channel_id, candidate_chain_id)
                    parent = chain[insert_idx - 1]
                    child = chain[insert_idx + 1] if insert_idx + 1 < len(chain) else None
                    return {
                        "mode": "p2p",
                        "chain_id": candidate_chain_id,
                        "position": insert_idx,
                        "chain_length": len(chain),
                        "parent_viewer_id": parent.viewer_id,
                        "child_viewer_id": child.viewer_id if child else None,
                        "buffer_overlap_seconds": P2P_BUFFER_OVERLAP_SECONDS,
                        "catchup_burst_seconds": P2P_CATCHUP_BURST_SECONDS,
                        "intermission_seconds": SHOW_INTERMISSION_SECONDS,
                    }

            # 2. Fallback to Bot Pool (first viewer on channel, can_peer=False, or all chains full)
            assigned = bot_pool.assign_bot(req.viewer_id)
            if not assigned:
                raise HTTPException(
                    status_code=503,
                    detail="All bots are at 10/10 capacity and no P2P chain slot is available.",
                )

            chain_id = self._new_chain_id(req.channel_id)
            root_node = PeerNode(
                viewer_id=req.viewer_id,
                channel_id=req.channel_id,
                chain_id=chain_id,
                can_peer=req.can_peer,
                can_seed=req.can_seed,
                upload_kbps=req.upload_kbps,
                is_wifi=req.is_wifi,
                uses_bot=True,
                bot_number=assigned["bot_number"],
                bot_token=assigned["bot_token"],
                current_msg_id=req.msg_id,
                last_byte_offset=req.byte_offset,
            )
            self._chains[chain_id] = [root_node]
            self._channel_chains.setdefault(req.channel_id, []).append(chain_id)
            self._viewer_map[req.viewer_id] = (req.channel_id, chain_id)
            return {
                "mode": "bot",
                "chain_id": chain_id,
                "position": 0,
                "chain_length": 1,
                "bot_number": assigned["bot_number"],
                "bot_token": assigned["bot_token"],
                "buffer_overlap_seconds": P2P_BUFFER_OVERLAP_SECONDS,
                "catchup_burst_seconds": P2P_CATCHUP_BURST_SECONDS,
                "intermission_seconds": SHOW_INTERMISSION_SECONDS,
            }

    def leave(self, viewer_id: str) -> Dict:
        with self._lock:
            return self._remove_viewer_unlocked(viewer_id)

    def signal_transition(self, req: TransitionRequest) -> Dict:
        """
        Called when a show/movie hits EOF on the chain root.
        Instructs the chain to keep the last P2P_BUFFER_OVERLAP_SECONDS of `eof_msg_id`
        cached for tail peers while pre-buffering `next_msg_id` during the 60s intermission.
        """
        with self._lock:
            loc = self._viewer_map.get(req.viewer_id)
            if not loc:
                return {"status": "not_in_chain"}

            _, chain_id = loc
            now = time.time()
            state = {
                "eof_msg_id": req.eof_msg_id,
                "next_msg_id": req.next_msg_id,
                "hold_overlap_seconds": P2P_BUFFER_OVERLAP_SECONDS,
                "intermission_seconds": SHOW_INTERMISSION_SECONDS,
                "next_show_starts_at": now + SHOW_INTERMISSION_SECONDS,
            }
            self._chain_transitions[chain_id] = state
            return {"status": "transition_scheduled", "chain_id": chain_id, **state}

    def report_health(self, req: HealthRequest) -> Dict:
        with self._lock:
            loc = self._viewer_map.get(req.viewer_id)
            if not loc:
                return {"status": "not_in_chain"}

            _, chain_id = loc
            chain = self._chains.get(chain_id, [])
            idx = next((i for i, n in enumerate(chain) if n.viewer_id == req.viewer_id), None)
            if idx is None:
                return {"status": "not_in_chain"}

            node = chain[idx]
            node.upload_kbps = req.upload_kbps
            node.is_wifi = req.is_wifi
            if req.msg_id is not None:
                node.current_msg_id = req.msg_id
            if req.byte_offset is not None:
                node.last_byte_offset = req.byte_offset

            now = time.time()
            transition = self._chain_transitions.get(chain_id)

            # Only consider demoting if this node is in the middle (not root, not already tail)
            is_middle = 0 < idx < len(chain) - 1
            if is_middle and req.upload_kbps < SLOW_UPLOAD_KBPS:
                if node.low_speed_since is None:
                    node.low_speed_since = now
                    return {
                        "status": "monitoring_slow_speed",
                        "swapped": False,
                        "transition": transition,
                    }

                sustained = (now - node.low_speed_since) >= SLOW_SUSTAIN_SECONDS
                cooldown_ok = (now - node.last_swap_ts) >= SWAP_COOLDOWN_SECONDS

                if sustained and cooldown_ok:
                    stronger_idx = next(
                        (i for i in range(idx + 1, len(chain)) if chain[i].is_strong()),
                        None,
                    )
                    if stronger_idx is not None:
                        promoted = chain.pop(stronger_idx)
                        slow_node = chain.pop(idx)
                        slow_node.low_speed_since = None
                        slow_node.last_swap_ts = now
                        promoted.last_swap_ts = now

                        chain.insert(idx, promoted)
                        chain.append(slow_node)
                        return {
                            "status": "swapped",
                            "swapped": True,
                            "chain_id": chain_id,
                            "demoted_to_tail": slow_node.viewer_id,
                            "promoted_viewer": promoted.viewer_id,
                            "new_parent_for_demoted": chain[-2].viewer_id,
                            "catchup_burst_seconds": P2P_CATCHUP_BURST_SECONDS,
                            "transition": transition,
                        }
            else:
                node.low_speed_since = None

            return {
                "status": "ok",
                "swapped": False,
                "position": idx,
                "transition": transition,
            }

    def stats(self) -> Dict:
        with self._lock:
            return {
                "max_chain_hops": MAX_CHAIN_HOPS,
                "intermission_seconds": SHOW_INTERMISSION_SECONDS,
                "buffer_overlap_seconds": P2P_BUFFER_OVERLAP_SECONDS,
                "catchup_burst_seconds": P2P_CATCHUP_BURST_SECONDS,
                "total_chains": len(self._chains),
                "total_chained_viewers": len(self._viewer_map),
                "chains": {
                    cid: [
                        {
                            "pos": i,
                            "viewer_id": n.viewer_id,
                            "uses_bot": n.uses_bot,
                            "bot_number": n.bot_number,
                            "can_peer": n.can_peer,
                            "can_seed": n.can_seed,
                            "upload_kbps": n.upload_kbps,
                            "is_wifi": n.is_wifi,
                            "msg_id": n.current_msg_id,
                            "byte_offset": n.last_byte_offset,
                        }
                        for i, n in enumerate(nodes)
                    ]
                    for cid, nodes in self._chains.items()
                },
            }


chain_manager = ChainManager()


@router.post("/join")
async def p2p_join(req: JoinRequest):
    return chain_manager.join(req)


@router.post("/leave")
async def p2p_leave(req: LeaveRequest):
    return chain_manager.leave(req.viewer_id)


@router.post("/health")
async def p2p_health(req: HealthRequest):
    return chain_manager.report_health(req)


@router.post("/transition")
async def p2p_transition(req: TransitionRequest):
    return chain_manager.signal_transition(req)


@router.get("/chains")
async def p2p_chains():
    return chain_manager.stats()
