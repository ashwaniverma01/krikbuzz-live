from __future__ import annotations

from typing import Any
import asyncpg
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_current_user
from app.db import get_pool
from app.models import PredictionRequest, UserPublic
from app.predictions_service import fetch_leaderboard
from app.scorecard import is_legal_delivery

router = APIRouter(prefix="/api/matches", tags=["predictions"])


@router.post("/{match_id}/predictions", status_code=status.HTTP_201_CREATED)
async def create_prediction(
    match_id: str,
    body: PredictionRequest,
    user: UserPublic = Depends(get_current_user),
) -> dict[str, Any]:
    pool = get_pool()
    async with pool.acquire() as conn:
        match_row = await conn.fetchrow("SELECT * FROM matches WHERE id = $1", match_id)
        if match_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

        if match_row["status"] == "completed":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Match is already completed")

        if body.over > int(match_row["overs_limit"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Over must be <= {match_row['overs_limit']}",
            )

        current_innings = int(match_row["current_innings"])
        if body.innings < current_innings:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Predictions are locked for completed innings",
            )

        # Lock check: if any ball in (innings, over) has already been bowled, over has started -> locked!
        started = await conn.fetchval(
            """
            SELECT 1 FROM balls
            WHERE match_id = $1 AND innings = $2 AND over_num = $3
            LIMIT 1
            """,
            match_id,
            body.innings,
            body.over,
        )
        if started:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Predictions are locked: innings {body.innings} over {body.over} has already started",
            )

        # Also reject if current legal balls already passed that over in the same innings
        if body.innings == current_innings:
            innings_balls = await conn.fetch(
                "SELECT extra_type FROM balls WHERE match_id = $1 AND innings = $2",
                match_id,
                current_innings,
            )
            legal_balls = sum(1 for b in innings_balls if is_legal_delivery(b["extra_type"]))
            current_over = (legal_balls // 6) + 1
            if body.over < current_over:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Predictions are locked for over {body.over}",
                )

        try:
            row = await conn.fetchrow(
                """
                INSERT INTO predictions (match_id, user_id, innings, over_num, bucket)
                VALUES ($1, $2::uuid, $3, $4, $5)
                RETURNING id::text, match_id, user_id::text, innings, over_num, bucket, points_awarded, created_at
                """,
                match_id,
                user.id,
                body.innings,
                body.over,
                body.bucket,
            )
        except asyncpg.UniqueViolationError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already submitted a prediction for this over",
            )

    return {
        "prediction": {
            "id": row["id"],
            "matchId": row["match_id"],
            "userId": row["user_id"],
            "innings": row["innings"],
            "over": row["over_num"],
            "bucket": row["bucket"],
            "pointsAwarded": row["points_awarded"],
            "createdAt": row["created_at"].isoformat(),
        }
    }


@router.get("/{match_id}/predictions/mine")
async def get_my_predictions(
    match_id: str,
    user: UserPublic = Depends(get_current_user),
) -> dict[str, Any]:
    pool = get_pool()
    rows = await pool.fetch(
        """
        SELECT id::text, innings, over_num, bucket, points_awarded, created_at
        FROM predictions
        WHERE match_id = $1 AND user_id = $2::uuid
        ORDER BY innings ASC, over_num ASC
        """,
        match_id,
        user.id,
    )
    return {
        "predictions": [
            {
                "id": r["id"],
                "innings": r["innings"],
                "over": r["over_num"],
                "bucket": r["bucket"],
                "pointsAwarded": r["points_awarded"],
                "createdAt": r["created_at"].isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/{match_id}/leaderboard")
async def get_leaderboard(match_id: str) -> dict[str, Any]:
    pool = get_pool()
    async with pool.acquire() as conn:
        exists = await conn.fetchval("SELECT 1 FROM matches WHERE id = $1", match_id)
        if not exists:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
        board = await fetch_leaderboard(conn, match_id)
    return {"leaderboard": board}
