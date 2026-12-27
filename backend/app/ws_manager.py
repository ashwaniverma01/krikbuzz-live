from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Optional
from fastapi import WebSocket

from app.config import get_settings
from app.db import get_pool
from app.redis_client import redis_manager

logger = logging.getLogger("krikbuzz.ws")


@dataclass(eq=False)
class ClientConnection:
    websocket: WebSocket
    match_id: str
    replaying: bool = True
    buffer: list[dict[str, Any]] = field(default_factory=list)
    last_sent_seq: int = 0


class WebSocketHub:
    """
    Manages WebSocket connections per match with:
    - Lossless replay from PostgreSQL (`since=<seq>`) + live buffer deduplication
    - Redis Pub/Sub fan-out across multiple backend instances (G1)
    - Graceful local fan-out fallback if Redis is unavailable
    """

    def __init__(self) -> None:
        self._clients: dict[str, set[ClientConnection]] = defaultdict(set)
        self._listener_task: Optional[asyncio.Task[None]] = None

    def channel_name(self, match_id: str) -> str:
        return f"krikbuzz:match:{match_id}"

    async def start_redis_listener(self) -> None:
        if not redis_manager.available or redis_manager.client is None:
            logger.info("WebSocketHub running in local fan-out mode (Redis not active).")
            return

        async def _listen() -> None:
            assert redis_manager.client is not None
            pubsub = redis_manager.client.pubsub()
            await pubsub.psubscribe("krikbuzz:match:*")
            logger.info("Subscribed to Redis Pub/Sub pattern krikbuzz:match:*")
            try:
                async for msg in pubsub.listen():
                    if msg.get("type") != "pmessage":
                        continue
                    channel = str(msg.get("channel", ""))
                    match_id = channel.split("krikbuzz:match:", 1)[-1]
                    raw_data = msg.get("data")
                    if not raw_data:
                        continue
                    try:
                        payload = json.loads(raw_data)
                        await self._fanout_local(match_id, payload)
                    except Exception as exc:
                        logger.warning("Failed to dispatch Redis message: %s", exc)
            except asyncio.CancelledError:
                await pubsub.punsubscribe("krikbuzz:match:*")
                await pubsub.aclose()
                raise
            except Exception as exc:
                logger.error("Redis Pub/Sub listener error: %s", exc)

        self._listener_task = asyncio.create_task(_listen())

    async def stop_redis_listener(self) -> None:
        if self._listener_task is not None:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
            self._listener_task = None

    async def broadcast(self, match_id: str, payload: dict[str, Any]) -> None:
        """Publish to Redis Pub/Sub if available, otherwise fan out locally."""
        if redis_manager.available and redis_manager.client is not None:
            await redis_manager.publish(
                self.channel_name(match_id),
                json.dumps(payload, default=str),
            )
        else:
            await self._fanout_local(match_id, payload)

    async def _fanout_local(self, match_id: str, payload: dict[str, Any]) -> None:
        clients = list(self._clients.get(match_id, ()))
        if not clients:
            return
        text = json.dumps(payload, default=str)
        dead: list[ClientConnection] = []

        async def _send_one(client: ClientConnection) -> None:
            if client.replaying:
                client.buffer.append(payload)
                return
            if payload.get("type") == "ball":
                seq = int(payload.get("seq", 0))
                if seq <= client.last_sent_seq:
                    return
                client.last_sent_seq = seq
            try:
                await client.websocket.send_text(text)
            except Exception:
                dead.append(client)

        await asyncio.gather(*(_send_one(c) for c in clients), return_exceptions=True)
        for c in dead:
            self._clients[match_id].discard(c)

    async def connect_and_replay(self, websocket: WebSocket, match_id: str, since: int) -> ClientConnection:
        await websocket.accept()
        client = ClientConnection(websocket=websocket, match_id=match_id, replaying=True, last_sent_seq=since)
        self._clients[match_id].add(client)

        pool = get_pool()
        rows = await pool.fetch(
            """
            SELECT id, match_id, seq, innings, over_num, ball_in_over, legal_ball_num,
                   batsman, non_striker, bowler, runs_batter, runs_extras, extra_type,
                   is_wicket, wicket_type, commentary, created_at
            FROM balls
            WHERE match_id = $1 AND seq > $2
            ORDER BY seq ASC
            """,
            match_id,
            since,
        )

        # 1. Send missed persisted balls in strict seq order
        for r in rows:
            ball_msg = {
                "type": "ball",
                "seq": r["seq"],
                "matchId": r["match_id"],
                "innings": r["innings"],
                "over": r["over_num"],
                "ball": r["ball_in_over"],
                "legalBallNum": r["legal_ball_num"],
                "batsman": r["batsman"],
                "nonStriker": r["non_striker"],
                "bowler": r["bowler"],
                "runsBatter": r["runs_batter"],
                "runsExtras": r["runs_extras"],
                "extraType": r["extra_type"],
                "isWicket": r["is_wicket"],
                "wicketType": r["wicket_type"],
                "commentary": r["commentary"],
                "createdAt": r["created_at"].isoformat(),
                "replayed": True,
            }
            await websocket.send_text(json.dumps(ball_msg))
            client.last_sent_seq = max(client.last_sent_seq, int(r["seq"]))

        # 2. Flush any live events buffered during the DB query, deduplicating balls by seq
        while client.buffer:
            buffered = client.buffer.pop(0)
            if buffered.get("type") == "ball":
                seq = int(buffered.get("seq", 0))
                if seq <= client.last_sent_seq:
                    continue
                client.last_sent_seq = seq
            await websocket.send_text(json.dumps(buffered, default=str))

        # 3. Switch to live streaming mode
        client.replaying = False
        return client

    def disconnect(self, client: ClientConnection) -> None:
        self._clients[client.match_id].discard(client)


ws_hub = WebSocketHub()
