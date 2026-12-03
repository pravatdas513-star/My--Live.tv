"""
BRANCH: p2p
Smart WebRTC 1-to-1 Self-Healing Chain Traffic Cop.
- Open networks (IPv6 / Broadband) hook onto existing P2P chains.
- Strict networks (IPv4 CGNAT) get direct bot slots (with make-before-break swap if needed).
- Chains cap at MAX_CHAIN_HOPS and auto-heal when any node disconnects.
"""
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from branches.bots.pool import bot_pool
from branches.config.settings import MAX_CHAIN_HOPS

router = APIRouter(tags=["p2p"])


@dataclass
class Peer:
    viewer_id: str
    channel_id: int
    nat_type: str  # "open" (IPv6/Broadband) or "strict" (CGNAT)
    ws: WebSocket
    mode: str = "bot"  # "bot" or "p2p"
    parent_id: Optional[str] = None
    child_id: Optional[str] = None
    chain_id: Optional[str] = None
    bot_index: Optional[int] = None


@dataclass
class Chain:
    chain_id: str
    nodes: List[str] = field(default_factory=list)  # [head_viewer_id, node2, node3, ...]


class ChannelSwarm:
    def __init__(self):
        # channel_id -> {viewer_id: Peer}
        self.peers: Dict[int, Dict[str, Peer]] = {}
        # channel_id -> [Chain, ...]
        self.chains: Dict[int, List[Chain]] = {}
        self._chain_seq = 0

    def _new_chain_id(self, channel_id: int) -> str:
        self._chain_seq += 1
        return f"ch{channel_id}_c{self._chain_seq}"

    async def _send(self, peer: Peer, payload: dict):
        try:
            await peer.ws.send_text(json.dumps(payload))
        except Exception:
            pass

    async def join(self, peer: Peer):
        ch = peer.channel_id
        self.peers.setdefault(ch, {})[peer.viewer_id] = peer
        chains = self.chains.setdefault(ch, [])

        # Rule 1: If viewer is OPEN (IPv6/Broadband), try to attach to an existing chain tail
        if peer.nat_type == "open":
            target_chain = self._find_open_chain(ch)
            if target_chain:
                parent_id = target_chain.nodes[-1]
                parent = self.peers[ch].get(parent_id)
                if parent:
                    peer.mode = "p2p"
                    peer.parent_id = parent_id
                    peer.chain_id = target_chain.chain_id
                    parent.child_id = peer.viewer_id
                    target_chain.nodes.append(peer.viewer_id)

                    await self._send(peer, {
                        "type": "role",
                        "mode": "p2p",
                        "parent_id": parent_id,
                    })
                    await self._send(parent, {
                        "type": "new_child",
                        "child_id": peer.viewer_id,
                    })
                    return

        # Rule 2: If viewer is STRICT and bot pool is pressured, swap with an OPEN chain head (make-before-break)
        if peer.nat_type == "strict" and bot_pool.is_pool_pressured():
            swapped = await self._try_make_before_break_swap(peer)
            if swapped:
                return

        # Rule 3: Otherwise, start a fresh chain head on the least-loaded bot
        await self._promote_to_bot_head(peer)

    def _find_open_chain(self, channel_id: int) -> Optional[Chain]:
        for chain in self.chains.get(channel_id, []):
            if 0 < len(chain.nodes) < MAX_CHAIN_HOPS:
                return chain
        return None

    async def _promote_to_bot_head(self, peer: Peer, existing_chain: Optional[Chain] = None):
        assignment = bot_pool.assign_bot(peer.viewer_id)
        peer.mode = "bot"
        peer.parent_id = None
        peer.bot_index = assignment["bot_index"] if assignment else None

        if existing_chain is None:
            chain = Chain(chain_id=self._new_chain_id(peer.channel_id), nodes=[peer.viewer_id])
            self.chains.setdefault(peer.channel_id, []).append(chain)
            peer.chain_id = chain.chain_id
        else:
            peer.chain_id = existing_chain.chain_id

        await self._send(peer, {
            "type": "role",
            "mode": "bot",
            "bot_index": assignment["bot_index"] if assignment else None,
            "bot_token": assignment["bot_token"] if assignment else None,
        })

    async def _try_make_before_break_swap(self, strict_peer: Peer) -> bool:
        """
        Find a chain whose head is an OPEN viewer, give the STRICT viewer a bot slot,
        and place the STRICT viewer ahead of the OPEN viewer (make-before-break).
        """
        ch = strict_peer.channel_id
        for chain in self.chains.get(ch, []):
            if not chain.nodes:
                continue
            head_id = chain.nodes[0]
            head_peer = self.peers[ch].get(head_id)
            if head_peer and head_peer.nat_type == "open":
                assignment = bot_pool.assign_bot(strict_peer.viewer_id)
                strict_peer.mode = "bot"
                strict_peer.chain_id = chain.chain_id
                strict_peer.child_id = head_peer.viewer_id
                strict_peer.bot_index = assignment["bot_index"] if assignment else None

                # Insert strict_peer at the head of the chain
                chain.nodes.insert(0, strict_peer.viewer_id)
                head_peer.parent_id = strict_peer.viewer_id
                head_peer.mode = "p2p"

                # Step 1: Give strict_peer the bot and tell it to feed head_peer
                await self._send(strict_peer, {
                    "type": "role",
                    "mode": "bot",
                    "bot_index": assignment["bot_index"] if assignment else None,
                    "bot_token": assignment["bot_token"] if assignment else None,
                    "child_id": head_peer.viewer_id,
                })
                # Step 2: Tell head_peer to switch to P2P from strict_peer (make-before-break)
                await self._send(head_peer, {
                    "type": "swap_to_p2p",
                    "parent_id": strict_peer.viewer_id,
                })
                bot_pool.release_bot(head_peer.viewer_id)
                head_peer.bot_index = None
                return True
        return False

    async def leave(self, peer: Peer):
        ch = peer.channel_id
        channel_peers = self.peers.get(ch, {})
        channel_peers.pop(peer.viewer_id, None)
        bot_pool.release_bot(peer.viewer_id)

        # Find the peer's chain and auto-heal
        chains = self.chains.get(ch, [])
        chain = next((c for c in chains if c.chain_id == peer.chain_id), None)
        if not chain or peer.viewer_id not in chain.nodes:
            return

        idx = chain.nodes.index(peer.viewer_id)
        chain.nodes.pop(idx)

        if not chain.nodes:
            chains.remove(chain)
            return

        # Case A: Head (Node 0) left -> Promote new Node 0 to direct Bot
        if idx == 0:
            new_head = channel_peers.get(chain.nodes[0])
            if new_head:
                new_head.parent_id = None
                await self._promote_to_bot_head(new_head, existing_chain=chain)
        # Case B: Middle node left -> Stitch parent directly to child
        elif idx < len(chain.nodes):
            parent = channel_peers.get(chain.nodes[idx - 1])
            child = channel_peers.get(chain.nodes[idx])
            if parent and child:
                parent.child_id = child.viewer_id
                child.parent_id = parent.viewer_id
                await self._send(child, {
                    "type": "role",
                    "mode": "p2p",
                    "parent_id": parent.viewer_id,
                })
                await self._send(parent, {
                    "type": "new_child",
                    "child_id": child.viewer_id,
                })

    async def relay_signal(self, channel_id: int, sender_id: str, target_id: str, data: dict):
        target = self.peers.get(channel_id, {}).get(target_id)
        if target:
            data["from"] = sender_id
            await self._send(target, data)


swarm = ChannelSwarm()


@router.websocket("/ws/channel/{channel_id}")
async def channel_ws(ws: WebSocket, channel_id: int, viewer_id: str, nat_type: str = "open"):
    """
    Query params:
      - viewer_id: unique ID generated by the Android app
      - nat_type: "open" (IPv6 or Broadband) | "strict" (blocked mobile CGNAT)
    """
    await ws.accept()
    peer = Peer(
        viewer_id=viewer_id,
        channel_id=channel_id,
        nat_type=nat_type if nat_type in ("open", "strict") else "strict",
        ws=ws,
    )
    await swarm.join(peer)

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type")

            # WebRTC SDP / ICE signaling relay
            if msg_type in ("offer", "answer", "ice") and msg.get("target_id"):
                await swarm.relay_signal(channel_id, viewer_id, msg["target_id"], msg)

            # Client reports Telegram FLOOD_WAIT on its assigned bot -> rotate immediately
            elif msg_type == "flood_wait":
                retry_sec = int(msg.get("retry_after", 30))
                if peer.bot_index is not None:
                    bot_pool.mark_cooldown(peer.bot_index, retry_sec)
                    bot_pool.release_bot(peer.viewer_id)
                    new_bot = bot_pool.assign_bot(peer.viewer_id)
                    peer.bot_index = new_bot["bot_index"] if new_bot else None
                    await swarm._send(peer, {
                        "type": "role",
                        "mode": "bot",
                        "bot_index": new_bot["bot_index"] if new_bot else None,
                        "bot_token": new_bot["bot_token"] if new_bot else None,
                    })
    except WebSocketDisconnect:
        await swarm.leave(peer)
    except Exception:
        await swarm.leave(peer)


@router.get("/api/p2p/stats")
async def get_p2p_stats():
    return {
        f"channel_{ch}": {
            "total_viewers": len(peers),
            "chains": [c.nodes for c in swarm.chains.get(ch, [])],
        }
        for ch, peers in swarm.peers.items()
    }
