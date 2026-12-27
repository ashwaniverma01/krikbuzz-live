from app.predictions_service import runs_to_bucket, score_prediction
from app.scorecard import calculate_run_rate, compute_scorecard, format_overs, is_legal_delivery
from app.ai_service import _ABUSE_RE


def test_format_overs_and_run_rate():
    assert format_overs(0) == "0.0"
    assert format_overs(6) == "1.0"
    assert format_overs(14) == "2.2"
    assert calculate_run_rate(0, 0) == 0.0
    assert calculate_run_rate(24, 12) == 12.0
    assert calculate_run_rate(15, 9) == 10.0


def test_legal_delivery():
    assert is_legal_delivery(None) is True
    assert is_legal_delivery("bye") is True
    assert is_legal_delivery("legbye") is True
    assert is_legal_delivery("wide") is False
    assert is_legal_delivery("noball") is False


def test_scorecard_counts_wides_without_legal_ball():
    match = {"id": "demo", "title": "IND vs AUS", "team_a": "IND", "team_b": "AUS", "overs_limit": 5, "status": "live", "current_innings": 1}
    balls = [
        {"seq": 1, "innings": 1, "over_num": 1, "ball_in_over": 1, "batsman": "R. Sharma", "non_striker": "Y. Jaiswal", "bowler": "M. Starc", "runs_batter": 4, "runs_extras": 0, "extra_type": None, "is_wicket": False, "wicket_type": None},
        {"seq": 2, "innings": 1, "over_num": 1, "ball_in_over": 2, "batsman": "R. Sharma", "non_striker": "Y. Jaiswal", "bowler": "M. Starc", "runs_batter": 0, "runs_extras": 1, "extra_type": "wide", "is_wicket": False, "wicket_type": None},
        {"seq": 3, "innings": 1, "over_num": 1, "ball_in_over": 2, "batsman": "R. Sharma", "non_striker": "Y. Jaiswal", "bowler": "M. Starc", "runs_batter": 0, "runs_extras": 0, "extra_type": None, "is_wicket": True, "wicket_type": "bowled"},
    ]
    sc = compute_scorecard(match, balls)
    assert sc["runs"] == 5
    assert sc["wickets"] == 1
    assert sc["legalBalls"] == 2
    assert sc["overs"] == "0.2"


def test_prediction_scoring():
    assert runs_to_bucket(0) == "0-5"
    assert runs_to_bucket(5) == "0-5"
    assert runs_to_bucket(6) == "6-10"
    assert runs_to_bucket(10) == "6-10"
    assert runs_to_bucket(11) == "11+"

    assert score_prediction("0-5", 4) == 10
    assert score_prediction("6-10", 4) == 3
    assert score_prediction("11+", 4) == 0
    assert score_prediction("6-10", 14) == 3
    assert score_prediction("11+", 14) == 10


def test_abuse_filter():
    assert _ABUSE_RE.search("Great six by Kohli!") is None
    assert _ABUSE_RE.search("You are a complete idiot") is not None
