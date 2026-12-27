from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status

from app.ai_service import moderate_chat_message
from app.auth import get_current_user
from app.db import get_pool
from app.models import ChatRequest, UserPublic
from app.redis_client import redis_manager
from app.ws_manager import ws_hub

router = APIRouter(prefix="/api/matches", tags=["chat"])


@router.get("/{match_id}/chat")
async def get_chat_history(match_id: str) -> dict[str, Any]:
    pool = get_pool()
    exists = await pool.fetchval("SELECT 1 FROM matches WHERE id = $1", match_id)
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    rows = await pool.fetch(
        """
        SELECT id::text, match_id, user_id::text, user_name, text, created_at
        FROM chat_messages
        WHERE match_id = $1
        ORDER BY created_at DESC
        LIMIT 60
        """,
        match_id,
    )
    messages = [
        {
            "id": r["id"],
            "matchId": r["match_id"],
            "userId": r["user_id"],
            "userName": r["user_name"],
            "text": r["text"],
            "createdAt": r["created_at"].isoformat(),
        }
        for r in reversed(rows)
    ]
    return {"messages": messages}


@router.post("/{match_id}/chat", status_code=status.HTTP_201_CREATED)
async def post_chat_message(
    match_id: str,
    body: ChatRequest,
    user: UserPublic = Depends(get_current_user),
) -> dict[str, Any]:
    pool = get_pool()
    exists = await pool.fetchval("SELECT 1 FROM matches WHERE id = $1", match_id)
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    # Rate limit: 5 messages per 10 seconds per user
    allowed_rl, retry_after = await redis_manager.check_rate_limit(
        key=f"rl:chat:{match_id}:{user.id}",
        limit=5,
        window_seconds=10,
    )
    if not allowed_rl:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded (max 5 messages per 10s). Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    # AI Moderation: HTTP 422 on abuse
    allowed_mod, reason = await moderate_chat_message(body.text)
    if not allowed_mod:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=reason,
        )

    row = await pool.fetchrow(
        """
        INSERT INTO chat_messages (match_id, user_id, user_name, text)
        VALUES ($1, $2::uuid, $3, $4)
        RETURNING id::text, match_id, user_id::text, user_name, text, created_at
        """,
        match_id,
        user.id,
        user.name,
        body.text.strip(),
    )

    msg_payload = {
        "type": "chat",
        "id": row["id"],
        "matchId": row["match_id"],
        "userId": row["user_id"],
        "userName": row["user_name"],
        "text": row["text"],
        "createdAt": row["created_at"].isoformat(),
    }
    await ws_hub.broadcast(match_id, msg_payload)
    return {"message": msg_payload}
