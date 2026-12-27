from __future__ import annotations

import asyncio
import json
import logging
import random
from typing import Any, Optional

from app.ai_service import generate_ball_commentary, generate_innings_summary
from app.config import get_settings
from app.db import get_pool
from app.predictions_service import score_completed_over
from app.scorecard import compute_scorecard, is_legal_delivery
from app.ws_manager import ws_hub

logger = logging.getLogger("krikbuzz.simulator")

TEAM_LINEUPS = {
    "IND": [
        "R. Sharma", "Y. Jaiswal", "V. Kohli", "S. Yadav",
        "R. Pant", "H. Pandya", "R. Jadeja", "A. Patel",
        "J. Bumrah", "M. Siraj", "A. Singh",
    ],
    "AUS": [
        "T. Head", "M. Marsh", "S. Smith", "G. Maxwell",
        "M. Stoinis", "T. David", "J. Inglis", "P. Cummins",
        "M. Starc", "A. Zampa", "J. Hazlewood",
    ],
}

TEAM_BOWLERS = {
    "IND": ["J. Bumrah", "M. Siraj", "A. Singh", "H. Pandya", "R. Jadeja"],
    "AUS": ["M. Starc", "P. Cummins", "J. Hazlewood", "A. Zampa", "G. Maxwell"],
}


class MatchSimulator:
    def __init__(self) -> None:
        self._task: Optional[asyncio.Task[None]] = None
        self._lock = asyncio.Lock()

    async def start_demo_loop(self) -> None:
        settings = get_settings()
        if not settings.simulator_enabled:
            logger.info("Demo ball simulator disabled on this instance.")
            return

        async def _loop() -> None:
            logger.info("Demo ball simulator started (interval=%.2fs)", settings.simulator_interval_sec)
            while True:
                try:
                    await asyncio.sleep(settings.simulator_interval_sec)
                    await self.deliver_next_ball("demo")
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.error("Simulator loop error: %s", exc)
                    await asyncio.sleep(2.0)

        self._task = asyncio.create_task(_loop())

    async def stop_demo_loop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def reset_match(self, match_id: str) -> dict[str, Any]:
        pool = get_pool()
        async with pool.acquire() as conn:
            # Keep seq monotonic even across resets by preserving a marker or starting after max seq
            await conn.execute("DELETE FROM predictions WHERE match_id = $1", match_id)
            await conn.execute("DELETE FROM balls WHERE match_id = $1", match_id)
            await conn.execute(
                """
                UPDATE matches
                SET status = 'live', current_innings = 1, innings_summary_json = '[]'::jsonb
                WHERE id = $1
                """,
                match_id,
            )
        await ws_hub.broadcast(match_id, {"type": "match_reset", "matchId": match_id})
        return {"status": "reset", "matchId": match_id}

    async def deliver_next_ball(self, match_id: str) -> dict[str, Any]:
        async with self._lock:
            pool = get_pool()
            async with pool.acquire() as conn:
                match_row = await conn.fetchrow("SELECT * FROM matches WHERE id = $1", match_id)
                if match_row is None:
                    raise ValueError(f"Match '{match_id}' not found")

                # If match is completed, loop demo match seamlessly
                if match_row["status"] == "completed":
                    if match_id == "demo":
                        # Archive/clear old balls while keeping seq strictly increasing!
                        max_seq = await conn.fetchval(
                            "SELECT COALESCE(MAX(seq), 0) FROM balls WHERE match_id = $1",
                            match_id,
                        )
                        await conn.execute("DELETE FROM predictions WHERE match_id = $1", match_id)
                        await conn.execute("DELETE FROM balls WHERE match_id = $1", match_id)
                        await conn.execute(
                            """
                            UPDATE matches
                            SET status = 'live', current_innings = 1, innings_summary_json = '[]'::jsonb
                            WHERE id = $1
                            """,
                            match_id,
                        )
                        await ws_hub.broadcast(
                            match_id,
                            {"type": "match_reset", "matchId": match_id, "lastSeq": int(max_seq or 0)},
                        )
                        match_row = await conn.fetchrow("SELECT * FROM matches WHERE id = $1", match_id)
                        next_seq = int(max_seq or 0) + 1
                    else:
                        return {"status": "completed", "matchId": match_id}
                else:
                    max_seq = await conn.fetchval(
                        "SELECT COALESCE(MAX(seq), 0) FROM balls WHERE match_id = $1",
                        match_id,
                    )
                    next_seq = int(max_seq or 0) + 1

                current_innings = int(match_row["current_innings"])
                overs_limit = int(match_row["overs_limit"])
                innings_balls = await conn.fetch(
                    """
                    SELECT * FROM balls
                    WHERE match_id = $1 AND innings = $2
                    ORDER BY seq ASC
                    """,
                    match_id,
                    current_innings,
                )

                batting_team = match_row["team_a"] if current_innings == 1 else match_row["team_b"]
                bowling_team = match_row["team_b"] if current_innings == 1 else match_row["team_a"]
                lineup = TEAM_LINEUPS.get(batting_team, TEAM_LINEUPS["IND"])
                bowlers = TEAM_BOWLERS.get(bowling_team, TEAM_BOWLERS["AUS"])

                legal_balls_so_far = sum(
                    1 for b in innings_balls if is_legal_delivery(b["extra_type"])
                )
                wickets_so_far = sum(1 for b in innings_balls if b["is_wicket"])

                over_num = (legal_balls_so_far // 6) + 1
                ball_in_over_idx = (legal_balls_so_far % 6) + 1

                # Determine striker, non-striker, bowler
                if not innings_balls:
                    striker = lineup[0]
                    non_striker = lineup[1]
                    next_batter_idx = 2
                else:
                    last = innings_balls[-1]
                    striker = last["batsman"]
                    non_striker = last["non_striker"]
                    next_batter_idx = min(len(lineup) - 1, wickets_so_far + 2)
                    if last["is_wicket"]:
                        striker = lineup[min(len(lineup) - 1, wickets_so_far + 1)]
                    elif (last["runs_batter"] % 2) == 1:
                        striker, non_striker = non_striker, striker
                    # Rotate strike at start of new over
                    if legal_balls_so_far > 0 and legal_balls_so_far % 6 == 0 and is_legal_delivery(last["extra_type"]):
                        striker, non_striker = non_striker, striker

                bowler = bowlers[(over_num - 1) % len(bowlers)]

                # Weighted realistic outcome
                roll = random.random()
                runs_batter = 0
                runs_extras = 0
                extra_type: Optional[str] = None
                is_wicket = False
                wicket_type: Optional[str] = None

                if roll < 0.28:
                    runs_batter = 0
                elif roll < 0.60:
                    runs_batter = 1
                elif roll < 0.72:
                    runs_batter = 2
                elif roll < 0.84:
                    runs_batter = 4
                elif roll < 0.91:
                    runs_batter = 6
                elif roll < 0.95:
                    extra_type = random.choice(["wide", "noball"])
                    runs_extras = 1
                    if extra_type == "noball" and random.random() < 0.35:
                        runs_batter = random.choice([1, 4])
                else:
                    is_wicket = True
                    wicket_type = random.choice(["caught", "bowled", "lbw", "caught & bowled"])

                legal = is_legal_delivery(extra_type)
                new_legal_total = legal_balls_so_far + (1 if legal else 0)
                new_wickets_total = wickets_so_far + (1 if is_wicket else 0)

                row = await conn.fetchrow(
                    """
                    INSERT INTO balls (
                        match_id, seq, innings, over_num, ball_in_over, legal_ball_num,
                        batsman, non_striker, bowler, runs_batter, runs_extras,
                        extra_type, is_wicket, wicket_type, commentary
                    )
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,'')
                    RETURNING *
                    """,
                    match_id,
                    next_seq,
                    current_innings,
                    over_num,
                    ball_in_over_idx,
                    new_legal_total,
                    striker,
                    non_striker,
                    bowler,
                    runs_batter,
                    runs_extras,
                    extra_type,
                    is_wicket,
                    wicket_type,
                )

                # Check if over or innings completed
                innings_ended = (new_legal_total >= overs_limit * 6) or (new_wickets_total >= 10)
                over_completed = (legal and (new_legal_total % 6 == 0)) or innings_ended

                leaderboard_update: Optional[list[dict[str, Any]]] = None
                if over_completed:
                    leaderboard_update = await score_completed_over(conn, match_id, current_innings, over_num)

                # Check target chase in innings 2
                all_balls = await conn.fetch(
                    "SELECT * FROM balls WHERE match_id = $1 ORDER BY seq ASC",
                    match_id,
                )
                scorecard = compute_scorecard(dict(match_row), [dict(b) for b in all_balls])

                if current_innings == 2 and scorecard.get("target") and scorecard["runs"] >= scorecard["target"]:
                    innings_ended = True

                completed_innings_num: Optional[int] = None
                if innings_ended:
                    completed_innings_num = current_innings
                    if current_innings == 1:
                        await conn.execute(
                            "UPDATE matches SET current_innings = 2, status = 'live' WHERE id = $1",
                            match_id,
                        )
                        scorecard["currentInnings"] = 2
                    else:
                        await conn.execute(
                            "UPDATE matches SET status = 'completed' WHERE id = $1",
                            match_id,
                        )
                        scorecard["status"] = "completed"

        ball_payload = {
            "type": "ball",
            "seq": row["seq"],
            "matchId": row["match_id"],
            "innings": row["innings"],
            "over": row["over_num"],
            "ball": row["ball_in_over"],
            "legalBallNum": row["legal_ball_num"],
            "batsman": row["batsman"],
            "nonStriker": row["non_striker"],
            "bowler": row["bowler"],
            "runsBatter": row["runs_batter"],
            "runsExtras": row["runs_extras"],
            "extraType": row["extra_type"],
            "isWicket": row["is_wicket"],
            "wicketType": row["wicket_type"],
            "commentary": row["commentary"],
            "createdAt": row["created_at"].isoformat(),
            "scorecard": scorecard,
        }

        # Hot path: broadcast ball immediately (< 50ms)
        await ws_hub.broadcast(match_id, ball_payload)

        if leaderboard_update is not None:
            await ws_hub.broadcast(
                match_id,
                {"type": "leaderboard", "matchId": match_id, "leaderboard": leaderboard_update},
            )

        # Cold path: async AI commentary (never blocks live feed)
        asyncio.create_task(self._attach_commentary(match_id, int(row["seq"]), ball_payload))

        # Cold path: G2 AI innings summary when innings ends
        if completed_innings_num is not None:
            asyncio.create_task(self._attach_innings_summary(match_id, completed_innings_num, scorecard))

        return ball_payload

    async def _attach_commentary(self, match_id: str, seq: int, ball_payload: dict[str, Any]) -> None:
        try:
            line = await generate_ball_commentary(ball_payload)
            pool = get_pool()
            await pool.execute(
                "UPDATE balls SET commentary = $1 WHERE match_id = $2 AND seq = $3",
                line,
                match_id,
                seq,
            )
            await ws_hub.broadcast(
                match_id,
                {"type": "commentary", "matchId": match_id, "seq": seq, "commentary": line},
            )
        except Exception as exc:
            logger.warning("Async commentary failed for seq=%s: %s", seq, exc)

    async def _attach_innings_summary(
        self, match_id: str, innings_num: int, scorecard: dict[str, Any]
    ) -> None:
        try:
            summary = await generate_innings_summary(innings_num, scorecard)
            pool = get_pool()
            row = await pool.fetchrow("SELECT innings_summary_json FROM matches WHERE id = $1", match_id)
            existing = []
            if row and row["innings_summary_json"]:
                val = row["innings_summary_json"]
                existing = json.loads(val) if isinstance(val, str) else list(val)
            existing = [s for s in existing if s.get("innings") != innings_num]
            existing.append(summary)
            await pool.execute(
                "UPDATE matches SET innings_summary_json = $1::jsonb WHERE id = $2",
                json.dumps(existing),
                match_id,
            )
            await ws_hub.broadcast(
                match_id,
                {"type": "innings_summary", "matchId": match_id, "summary": summary},
            )
        except Exception as exc:
            logger.warning("Async innings summary failed: %s", exc)


simulator = MatchSimulator()
