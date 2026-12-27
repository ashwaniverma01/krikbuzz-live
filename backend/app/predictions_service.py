from __future__ import annotations

from typing import Any
import asyncpg

BUCKETS = ("0-5", "6-10", "11+")


def runs_to_bucket(runs: int) -> str:
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def score_prediction(predicted_bucket: str, actual_runs: int) -> int:
    actual_bucket = runs_to_bucket(actual_runs)
    pred_idx = BUCKETS.index(predicted_bucket)
    actual_idx = BUCKETS.index(actual_bucket)
    diff = abs(pred_idx - actual_idx)
    if diff == 0:
        return 10
    if diff == 1:
        return 3
    return 0


async def score_completed_over(
    conn: asyncpg.Connection,
    match_id: str,
    innings: int,
    over_num: int,
) -> list[dict[str, Any]]:
    """
    Calculate total runs in (innings, over_num) and score all unscored predictions for it.
    Returns updated leaderboard rows.
    """
    actual_runs = await conn.fetchval(
        """
        SELECT COALESCE(SUM(runs_batter + runs_extras), 0)
        FROM balls
        WHERE match_id = $1 AND innings = $2 AND over_num = $3
        """,
        match_id,
        innings,
        over_num,
    )
    actual_runs = int(actual_runs or 0)

    preds = await conn.fetch(
        """
        SELECT id, bucket
        FROM predictions
        WHERE match_id = $1 AND innings = $2 AND over_num = $3 AND points_awarded IS NULL
        """,
        match_id,
        innings,
        over_num,
    )

    for p in preds:
        pts = score_prediction(p["bucket"], actual_runs)
        await conn.execute(
            "UPDATE predictions SET points_awarded = $1 WHERE id = $2",
            pts,
            p["id"],
        )

    return await fetch_leaderboard(conn, match_id)


async def fetch_leaderboard(conn: asyncpg.Connection, match_id: str) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """
        SELECT
            u.id::text AS user_id,
            u.name AS name,
            COALESCE(SUM(p.points_awarded), 0)::int AS points,
            COUNT(p.id)::int AS total_predictions,
            COUNT(p.id) FILTER (WHERE p.points_awarded = 10)::int AS exact_hits
        FROM predictions p
        JOIN users u ON u.id = p.user_id
        WHERE p.match_id = $1
        GROUP BY u.id, u.name
        ORDER BY points DESC, exact_hits DESC, u.name ASC
        LIMIT 50
        """,
        match_id,
    )
    return [
        {
            "rank": idx + 1,
            "userId": r["user_id"],
            "name": r["name"],
            "points": r["points"],
            "totalPredictions": r["total_predictions"],
            "exactHits": r["exact_hits"],
        }
        for idx, r in enumerate(rows)
    ]
