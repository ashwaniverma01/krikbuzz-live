from __future__ import annotations

import json
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import require_admin
from app.db import get_pool
from app.models import SimulateRequest, UserPublic
from app.scorecard import compute_scorecard
from app.simulator import simulator

router = APIRouter(prefix="/api/matches", tags=["matches"])


def _serialize_ball(r: Any) -> dict[str, Any]:
    return {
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
    }


@router.get("")
async def list_matches() -> dict[str, Any]:
    pool = get_pool()
    rows = await pool.fetch("SELECT * FROM matches ORDER BY created_at ASC")
    matches_out = []
    for m in rows:
        balls = await pool.fetch(
            "SELECT * FROM balls WHERE match_id = $1 ORDER BY seq ASC",
            m["id"],
        )
        sc = compute_scorecard(dict(m), [dict(b) for b in balls])
        summaries = m["innings_summary_json"]
        if isinstance(summaries, str):
            summaries = json.loads(summaries)
        matches_out.append(
            {
                "id": m["id"],
                "title": m["title"],
                "teamA": m["team_a"],
                "teamB": m["team_b"],
                "oversLimit": m["overs_limit"],
                "status": m["status"],
                "currentInnings": m["current_innings"],
                "scorecard": sc,
                "inningsSummaries": summaries or [],
            }
        )
    return {"matches": matches_out}


@router.get("/{match_id}/scorecard")
async def get_scorecard(match_id: str) -> dict[str, Any]:
    pool = get_pool()
    m = await pool.fetchrow("SELECT * FROM matches WHERE id = $1", match_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    balls = await pool.fetch("SELECT * FROM balls WHERE match_id = $1 ORDER BY seq ASC", match_id)
    sc = compute_scorecard(dict(m), [dict(b) for b in balls])
    summaries = m["innings_summary_json"]
    if isinstance(summaries, str):
        summaries = json.loads(summaries)
    sc["inningsSummaries"] = summaries or []
    return sc


@router.get("/{match_id}/balls")
async def get_balls(
    match_id: str,
    since: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    pool = get_pool()
    exists = await pool.fetchval("SELECT 1 FROM matches WHERE id = $1", match_id)
    if not exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    rows = await pool.fetch(
        """
        SELECT * FROM balls
        WHERE match_id = $1 AND seq > $2
        ORDER BY seq ASC
        """,
        match_id,
        since,
    )
    return {"balls": [_serialize_ball(r) for r in rows]}


@router.post("/{match_id}/simulate")
async def simulate_match(
    match_id: str,
    body: Optional[SimulateRequest] = None,
    _admin: UserPublic = Depends(require_admin),
) -> dict[str, Any]:
    req = body or SimulateRequest()
    if req.action == "reset":
        return await simulator.reset_match(match_id)

    delivered = []
    for _ in range(req.count):
        try:
            ball = await simulator.deliver_next_ball(match_id)
            delivered.append(ball)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return {"delivered": delivered, "count": len(delivered)}
