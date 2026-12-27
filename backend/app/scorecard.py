from __future__ import annotations

from collections import defaultdict
from typing import Any


def format_overs(legal_balls: int) -> str:
    """Format legal ball count into standard cricket overs string e.g. 14 -> '2.2'."""
    return f"{legal_balls // 6}.{legal_balls % 6}"


def calculate_run_rate(runs: int, legal_balls: int) -> float:
    """Compute current run rate (runs per 6 legal balls)."""
    if legal_balls <= 0:
        return 0.0
    return round(runs / (legal_balls / 6.0), 2)


def is_legal_delivery(extra_type: str | None) -> bool:
    """Wides and no-balls do not count as legal deliveries."""
    return extra_type not in ("wide", "noball")


def compute_scorecard(match_row: dict[str, Any], balls: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Deterministically compute full match scorecard & stats from persisted balls.
    Used both for REST/WS scoreboard snapshots and as the grounded context for 'Ask the match'.
    """
    innings_stats: dict[int, dict[str, Any]] = {}
    batting_cards: dict[int, dict[str, dict[str, Any]]] = defaultdict(dict)
    bowling_cards: dict[int, dict[str, dict[str, Any]]] = defaultdict(dict)
    over_totals: dict[tuple[int, int], int] = defaultdict(int)
    fall_of_wickets: dict[int, list[dict[str, Any]]] = defaultdict(list)

    for b in balls:
        inn = int(b["innings"])
        if inn not in innings_stats:
            batting_team = match_row["team_a"] if inn == 1 else match_row["team_b"]
            bowling_team = match_row["team_b"] if inn == 1 else match_row["team_a"]
            innings_stats[inn] = {
                "innings": inn,
                "battingTeam": batting_team,
                "bowlingTeam": bowling_team,
                "runs": 0,
                "wickets": 0,
                "legalBalls": 0,
                "overs": "0.0",
                "runRate": 0.0,
                "extras": {"total": 0, "wide": 0, "noball": 0, "bye": 0, "legbye": 0},
            }

        st = innings_stats[inn]
        runs_batter = int(b["runs_batter"])
        runs_extras = int(b["runs_extras"])
        total_ball_runs = runs_batter + runs_extras
        extra_type = b.get("extra_type")
        legal = is_legal_delivery(extra_type)

        st["runs"] += total_ball_runs
        if legal:
            st["legalBalls"] += 1
        if b["is_wicket"]:
            st["wickets"] += 1

        if extra_type in ("wide", "noball", "bye", "legbye"):
            st["extras"]["total"] += runs_extras
            st["extras"][extra_type] += runs_extras

        over_num = int(b["over_num"])
        over_totals[(inn, over_num)] += total_ball_runs

        # Batting card
        batsman = b["batsman"]
        if batsman not in batting_cards[inn]:
            batting_cards[inn][batsman] = {
                "name": batsman,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "out": False,
                "wicketType": None,
                "strikeRate": 0.0,
            }
        bat = batting_cards[inn][batsman]
        bat["runs"] += runs_batter
        if extra_type != "wide":
            bat["balls"] += 1
        if runs_batter == 4:
            bat["fours"] += 1
        elif runs_batter == 6:
            bat["sixes"] += 1
        if b["is_wicket"]:
            bat["out"] = True
            bat["wicketType"] = b.get("wicket_type") or "out"
            fall_of_wickets[inn].append(
                {
                    "wicket": st["wickets"],
                    "score": st["runs"],
                    "over": format_overs(st["legalBalls"]),
                    "batsman": batsman,
                    "bowler": b["bowler"],
                    "type": bat["wicketType"],
                }
            )
        bat["strikeRate"] = round((bat["runs"] / bat["balls"]) * 100, 1) if bat["balls"] > 0 else 0.0

        # Bowling card
        bowler = b["bowler"]
        if bowler not in bowling_cards[inn]:
            bowling_cards[inn][bowler] = {
                "name": bowler,
                "legalBalls": 0,
                "overs": "0.0",
                "runs": 0,
                "wickets": 0,
                "economy": 0.0,
            }
        bowl = bowling_cards[inn][bowler]
        if extra_type not in ("bye", "legbye"):
            bowl["runs"] += total_ball_runs
        if legal:
            bowl["legalBalls"] += 1
        if b["is_wicket"] and b.get("wicket_type") != "run out":
            bowl["wickets"] += 1
        bowl["overs"] = format_overs(bowl["legalBalls"])
        bowl["economy"] = calculate_run_rate(bowl["runs"], bowl["legalBalls"])

    for inn, st in innings_stats.items():
        st["overs"] = format_overs(st["legalBalls"])
        st["runRate"] = calculate_run_rate(st["runs"], st["legalBalls"])

    current_innings = int(match_row.get("current_innings", 1))
    active_st = innings_stats.get(
        current_innings,
        {
            "innings": current_innings,
            "battingTeam": match_row["team_a"] if current_innings == 1 else match_row["team_b"],
            "bowlingTeam": match_row["team_b"] if current_innings == 1 else match_row["team_a"],
            "runs": 0,
            "wickets": 0,
            "legalBalls": 0,
            "overs": "0.0",
            "runRate": 0.0,
            "extras": {"total": 0, "wide": 0, "noball": 0, "bye": 0, "legbye": 0},
        },
    )

    last_ball = balls[-1] if balls else None
    recent_balls = [
        {
            "seq": b["seq"],
            "innings": b["innings"],
            "over": b["over_num"],
            "ball": b["ball_in_over"],
            "label": (
                "W"
                if b["is_wicket"]
                else (
                    f"{b['runs_batter'] + b['runs_extras']}wd"
                    if b.get("extra_type") == "wide"
                    else (
                        f"{b['runs_batter'] + b['runs_extras']}nb"
                        if b.get("extra_type") == "noball"
                        else str(b["runs_batter"] + b["runs_extras"])
                    )
                )
            ),
            "runs": b["runs_batter"] + b["runs_extras"],
            "isWicket": b["is_wicket"],
        }
        for b in balls[-6:]
    ]

    target = None
    if current_innings == 2 and 1 in innings_stats:
        target = innings_stats[1]["runs"] + 1

    # Current over index (1-based) for predictions
    current_over_num = (active_st["legalBalls"] // 6) + 1

    return {
        "matchId": match_row["id"],
        "title": match_row["title"],
        "teamA": match_row["team_a"],
        "teamB": match_row["team_b"],
        "oversLimit": match_row["overs_limit"],
        "status": match_row["status"],
        "currentInnings": current_innings,
        "currentOver": current_over_num,
        "target": target,
        "runs": active_st["runs"],
        "wickets": active_st["wickets"],
        "overs": active_st["overs"],
        "legalBalls": active_st["legalBalls"],
        "runRate": active_st["runRate"],
        "battingTeam": active_st["battingTeam"],
        "bowlingTeam": active_st["bowlingTeam"],
        "currentBatsman": last_ball["batsman"] if last_ball else None,
        "currentNonStriker": last_ball["non_striker"] if last_ball else None,
        "currentBowler": last_ball["bowler"] if last_ball else None,
        "recentBalls": recent_balls,
        "innings": {str(k): v for k, v in innings_stats.items()},
        "batting": {str(k): list(v.values()) for k, v in batting_cards.items()},
        "bowling": {str(k): list(v.values()) for k, v in bowling_cards.items()},
        "fallOfWickets": {str(k): v for k, v in fall_of_wickets.items()},
        "overTotals": {f"{k[0]}.{k[1]}": v for k, v in over_totals.items()},
        "lastSeq": last_ball["seq"] if last_ball else 0,
    }
