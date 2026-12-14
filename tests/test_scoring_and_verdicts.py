from core.config import load_rubric
from core.engine import compute_scorecard, evaluate_verdict


def test_rubric_weights_sum_to_100():
    rubric = load_rubric()
    assert rubric["version"] == "1.0.0"
    assert sum(d["weight"] for d in rubric["dimensions"]) == 100


def test_verdict_thresholds_single_source_of_truth():
    rubric = load_rubric()
    assert evaluate_verdict(85, 5, rubric)["status"] == "GREENLIT"
    # High score without enough approvals drops to REVISE
    assert evaluate_verdict(90, 4, rubric)["status"] == "REVISE"
    # 70-84 range is REVISE
    assert evaluate_verdict(82, 7, rubric)["status"] == "REVISE"
    assert evaluate_verdict(70, 5, rubric)["status"] == "REVISE"
    # Below 70 is REJECTED regardless of approvals
    assert evaluate_verdict(69, 7, rubric)["status"] == "REJECTED"


def test_scorecard_uses_ministry_scores_and_tracks_rubric_version():
    votes = [
        {"ministry_id": "01", "score": 90},
        {"ministry_id": "03", "score": 80},
        {"ministry_id": "04", "score": 100},
        {"ministry_id": "05", "score": 80},
        {"ministry_id": "08", "score": 90},
        {"ministry_id": "10", "score": 70},
        {"ministry_id": "11", "score": 80},
    ]
    sc = compute_scorecard(votes)
    assert sc["rubric_version"] == "1.0.0"
    assert sc["breakdown"]["Historical Credibility"]["raw_percent"] == 90.0
    assert sc["breakdown"]["Title & Thumbnail Potential"]["raw_percent"] == 100.0
    assert 0 <= sc["total_score"] <= 100
