import json
from unittest.mock import MagicMock

from core.db import get_connection
from core.engine import Ashoka10Engine, compute_scorecard
from core.evidence import (
    build_evidence_bundle,
    check_saturation_vs_demand,
    detect_outliers,
    mine_repeated_questions,
    mine_title_patterns,
    scope_evidence_for_ministry,
    verify_evidence_citation,
)
from core.gateway import DirectModelGateway
from core.youtube_recon import YouTubeCompetitorRecon, parse_iso8601_duration


def test_parse_iso8601_duration():
    assert parse_iso8601_duration("PT12M34S") == 754
    assert parse_iso8601_duration("PT1H2M3S") == 3723
    assert parse_iso8601_duration("PT45S") == 45
    assert parse_iso8601_duration("") is None


def test_collect_competitor_videos_and_db_persistence(monkeypatch, isolated_paths):
    recon = YouTubeCompetitorRecon(api_key="yt-test-key")

    def fake_get(url, params=None, timeout=None):
        resp = MagicMock(status_code=200)
        if url.endswith("/search"):
            resp.json.return_value = {
                "items": [{"id": {"videoId": "vid_out1"}}, {"id": {"videoId": "vid_base1"}}]
            }
        elif url.endswith("/videos") and "contentDetails" in (params or {}).get("part", ""):
            resp.json.return_value = {
                "items": [
                    {
                        "id": "vid_out1",
                        "snippet": {
                            "title": "Why 1177 BC Collapsed Overnight",
                            "channelId": "ch_1",
                            "channelTitle": "ArchiveChannel",
                            "publishedAt": "2026-11-01T00:00:00Z",
                        },
                        "statistics": {"viewCount": "600000"},
                        "contentDetails": {"duration": "PT14M20S"},
                    },
                    {
                        "id": "vid_base1",
                        "snippet": {
                            "title": "Bronze Age Trade Routes Explained",
                            "channelId": "ch_1",
                            "channelTitle": "ArchiveChannel",
                            "publishedAt": "2026-10-01T00:00:00Z",
                        },
                        "statistics": {"viewCount": "80000"},
                        "contentDetails": {"duration": "PT10M00S"},
                    },
                ]
            }
        elif url.endswith("/channels"):
            resp.json.return_value = {
                "items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU_1"}}}]
            }
        elif url.endswith("/playlistItems"):
            resp.json.return_value = {
                "items": [
                    {"contentDetails": {"videoId": "u1"}},
                    {"contentDetails": {"videoId": "u2"}},
                    {"contentDetails": {"videoId": "u3"}},
                ]
            }
        elif url.endswith("/videos"):
            resp.json.return_value = {
                "items": [
                    {"statistics": {"viewCount": "100000"}},
                    {"statistics": {"viewCount": "150000"}},
                    {"statistics": {"viewCount": "200000"}},
                ]
            }
        return resp

    monkeypatch.setattr("core.youtube_recon.requests.get", fake_get)

    collected = recon.collect_competitor_videos("Bronze Age Collapse")
    assert collected["status"] == "LIVE_YOUTUBE_API_VERIFIED"
    assert collected["sample_size"] == 2
    v_out = collected["videos"][0]
    assert v_out["channel_median_views"] == 150000.0
    assert v_out["outlier_ratio"] == 4.0
    assert v_out["duration_seconds"] == 860

    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM competitor_videos").fetchall()
        assert len(rows) == 2

    outliers = detect_outliers(collected["videos"], threshold=2.0)
    assert outliers["outlier_count"] == 1
    assert outliers["outliers"][0]["video_id"] == "vid_out1"

    patterns = mine_title_patterns(collected["videos"])
    assert patterns["sample_size"] == 2
    assert patterns["contains_number_count"] == 1
    assert patterns["outlier_vs_baseline"]["status"] == "ok"


def test_saturation_vs_demand_insufficient_under_min_sample():
    res = check_saturation_vs_demand([{"views": 1000}])
    assert res["status"] == "insufficient data"
    assert res["sample_size"] == 1


def test_comment_miner_finds_repeated_questions():
    batches = [
        {
            "video_id": "v1",
            "comments": [
                {"text": "Why did the Sea Peoples attack Egypt?", "like_count": 10},
                {"text": "Wait, why did the Sea Peoples attack Egypt so suddenly?", "like_count": 5},
                {"text": "Great video!", "like_count": 2},
            ],
        }
    ]
    res = mine_repeated_questions(batches, min_frequency=2)
    assert res["status"] == "ok"
    assert res["sample_size"] == 3
    assert len(res["repeated_questions"]) >= 1
    assert res["repeated_questions"][0]["count"] == 2


def test_scoped_evidence_and_prompt_declaration():
    bundle = {
        "topic": "Dyatlov Pass",
        "title_patterns": {"avg_char_length": 44},
        "policy_heuristic": {"risk_score": 0},
        "outliers": {"outlier_count": 1},
    }
    sliced_08 = scope_evidence_for_ministry(bundle, ["topic", "policy_heuristic"])
    assert set(sliced_08.keys()) == {"topic", "policy_heuristic"}
    assert "title_patterns" not in sliced_08

    engine = Ashoka10Engine(offline_only=True)
    assert "[topic, policy_heuristic]" in engine.agents["08"].system_prompt
    assert "RED-TEAM CITATION RULE" in engine.agents["11"].system_prompt


def test_young_viewer_uncited_opinion_weighted_lower():
    bundle = {
        "sample_size": 1,
        "competitor_summary": {
            "top_videos": [
                {
                    "video_id": "abc12345",
                    "url": "https://www.youtube.com/watch?v=abc12345",
                    "title": "Hidden Secret of Dyatlov",
                    "views": 450000,
                    "outlier_ratio": 3.5,
                }
            ]
        },
        "saturation_vs_demand": {"status": "ok", "sample_size": 1, "median_views": 450000, "outlier_count": 1},
        "comment_questions": {"repeated_questions": []},
    }
    uncited = verify_evidence_citation("This sounds boring and slow.", bundle)
    assert uncited["tag"] == "opinion"

    cited = verify_evidence_citation(
        "Viewer interest is proven by https://www.youtube.com/watch?v=abc12345 with 450,000 views (3.5x).",
        bundle,
    )
    assert cited["tag"] == "evidence_cited"

    base_votes = [
        {"ministry_id": "01", "score": 90, "weight_applied": 1.0},
        {"ministry_id": "03", "score": 90, "weight_applied": 1.0},
        {"ministry_id": "04", "score": 90, "weight_applied": 1.0},
        {"ministry_id": "05", "score": 90, "weight_applied": 1.0},
        {"ministry_id": "08", "score": 90, "weight_applied": 1.0},
        {"ministry_id": "10", "score": 90, "weight_applied": 1.0},
    ]
    sc_uncited = compute_scorecard(base_votes + [{"ministry_id": "11", "score": 50, "weight_applied": 0.5}])
    sc_cited = compute_scorecard(base_votes + [{"ministry_id": "11", "score": 50, "weight_applied": 1.0}])
    # Uncited opinion (w=0.5) lowers Dimension 'Viewer Retention Potential' less than cited (w=1.0)
    assert sc_uncited["breakdown"]["Viewer Retention Potential"]["raw_percent"] > sc_cited["breakdown"]["Viewer Retention Potential"]["raw_percent"]


def test_engine_verdict_lists_supporting_evidence_and_tags_yv_vote(isolated_paths):
    engine = Ashoka10Engine(offline_only=True)
    res = engine.run_debate("Dyatlov Pass Evidence Test", offline=True)
    assert isinstance(res["supporting_evidence"], list)
    assert res["supporting_evidence"][0]["type"] == "insufficient_data"
    assert res["supporting_evidence"][0]["sample_size"] == 0

    with get_connection() as conn:
        yv = conn.execute(
            "SELECT evidence_tag, weight_applied FROM ministry_votes WHERE ministry_id = '11' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert yv["evidence_tag"] == "opinion"
        assert yv["weight_applied"] == 0.5
