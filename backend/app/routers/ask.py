from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.ai_service import ask_match_ai
from app.db import get_pool
from app.models import AskRequest
from app.scorecard import compute_scorecard

router = APIRouter(prefix="/api/matches", tags=["ask"])


@router.post("/{match_id}/ask")
async def ask_match(match_id: str, body: AskRequest) -> dict[str, str]:
    pool = get_pool()
    match_row = await pool.fetchrow("SELECT * FROM matches WHERE id = $1", match_id)
    if match_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    balls = await pool.fetch(
        "SELECT * FROM balls WHERE match_id = $1 ORDER BY seq ASC",
        match_id,
    )
    scorecard = compute_scorecard(dict(match_row), [dict(b) for b in balls])
    answer = await ask_match_ai(body.question, scorecard)
    return {"answer": answer}
