from __future__ import annotations

import logging
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.ws_manager import ws_hub

logger = logging.getLogger("krikbuzz.ws.router")

router = APIRouter(tags=["websocket"])


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    matchId: str = Query(default="demo"),
    since: int = Query(default=0, ge=0),
) -> None:
    client = await ws_hub.connect_and_replay(websocket, matchId, since)
    try:
        while True:
            # Keep connection alive; ignore any client ping/keepalive text
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_hub.disconnect(client)
    except Exception as exc:
        logger.debug("WebSocket closed (%s): %s", matchId, exc)
        ws_hub.disconnect(client)
