"""v1.3.0 discover fixes: clean queries (angle modifiers separate),
Shorts/duration filtering, and a relevance check against the topic.
All mock data — no network, no API key."""
from core.discover import (
    build_discover_queries,
    discover_topic_gaps,
    filter_videos,
    is_short,
    relevance_score,
)

MODIFIERS = ["untold", "mystery", "collapse", "declassified"]


def _video(vid, title, duration_seconds=720, outlier=4.5, views=450000,
           published="2025-01-10", keyword="ancient shipwrecks"):
    return {
        "video_id": vid, "niche_keyword": keyword, "title": title,
        "channel_id": "c1", "channel": "DeepHistory", "views": views,
        "published_at": published, "duration": "PT12M",
        "duration_seconds": duration_seconds,
        "channel_median_views": 100000, "outlier_ratio": outlier,
        "url": f"https://www.youtube.com/watch?v={vid}",
        "collected_at": "2026-12-01",
    }


class FakeRecon:
    """Records the queries discover actually searches; returns mock rows."""
    has_credentials = True
    api_key = "mock-not-a-real-key"

    def __init__(self, videos):
        self.videos = videos
        self.queries = []

    def collect_competitor_videos(self, query, max_results=None,
                                  offline_only=False, save_to_db=True):
        self.queries.append(query)
        return {"status": "LIVE_YOUTUBE_API_VERIFIED", "videos": list(self.videos)}


def test_queries_are_clean_modifiers_stay_separate():
    assert build_discover_queries("ancient shipwrecks", MODIFIERS) == ["ancient shipwrecks"]
    opted_in = build_discover_queries("ancient shipwrecks", MODIFIERS,
                                      include_modifiers=True)
    assert opted_in[0] == "ancient shipwrecks"
    assert "ancient shipwrecks mystery" in opted_in  # only when opted in


def test_shorts_and_duration_filtering():
    assert is_short(_video("a", "Ancient Shipwreck Found", duration_seconds=45))
    assert is_short(_video("b", "Ancient Shipwreck #shorts", duration_seconds=900))
    assert not is_short(_video("c", "Ancient Shipwreck Found", duration_seconds=720))
    assert not is_short(_video("d", "Ancient Shipwreck Found", duration_seconds=None))


def test_relevance_check_against_topic():
    assert relevance_score("The Ancient Shipwreck Nobody Explains",
                           "ancient shipwrecks") == 1.0
    # Stem/plural tolerant: 'wreck' counts toward 'shipwrecks'.
    assert relevance_score("Roman Wreck Found Intact", "ancient shipwrecks") == 0.5
    # The modifier is not part of the topic: 'mystery' alone is irrelevant.
    assert relevance_score("Unsolved Mystery Compilation",
                           "ancient shipwrecks mystery") == 0.0
    assert relevance_score("Top 10 Funny Cat Moments", "ancient shipwrecks") == 0.0


def test_filter_videos_reports_drops():
    videos = [
        _video("keep", "Ancient Shipwreck Cargo Found Intact"),
        _video("short", "Ancient Shipwreck in 30 Seconds", duration_seconds=30),
        _video("off", "Funny Cat Moments Compilation"),
    ]
    kept, dropped = filter_videos(videos, "ancient shipwrecks", MODIFIERS)
    assert [v["video_id"] for v in kept] == ["keep"]
    assert kept[0]["relevance_score"] == 1.0
    assert dropped == {"shorts_or_too_short": 1, "irrelevant": 1}


def test_discover_searches_clean_query_and_finds_gap(isolated_paths):
    mock = [
        _video("gap_v1", "The Ancient Shipwreck Nobody Explains", outlier=4.5),
        _video("gap_v2", "Ancient Shipwrecks of Rome", outlier=1.12, views=90000,
               published="2025-02-01"),
        # Pollution the old modifier queries dragged in: a viral Short and
        # an off-topic outlier. Both must be filtered, not become the gap.
        _video("short_v", "Ancient Shipwreck Hack #shorts", duration_seconds=38,
               outlier=40.0, views=4000000),
        _video("cat_v", "Funny Cat Moments", outlier=30.0, views=3000000),
    ]
    recon = FakeRecon(mock)
    res = discover_topic_gaps("ancient shipwrecks", recon=recon)
    assert recon.queries == ["ancient shipwrecks"]  # no modifier pollution
    assert res["status"] == "ok"
    assert res["queries_used"] == ["ancient shipwrecks"]
    assert res["angle_suggestions"] == MODIFIERS
    assert res["angle_modifiers_in_queries"] is False
    assert res["raw_sample_size"] == 4
    assert res["sample_size"] == 2
    assert res["filtered_out"] == {"shorts_or_too_short": 1, "irrelevant": 1}
    gap = res["topic_gaps"][0]
    assert gap["topic_cluster"] == "ancient shipwrecks"
    assert gap["max_outlier_ratio"] == 4.5
    assert [e["video_id"] for e in gap["evidence"]] == ["gap_v1"]


def test_discover_all_filtered_is_honest_not_empty_gap(isolated_paths):
    recon = FakeRecon([_video("s1", "Shipwreck #shorts", duration_seconds=20)])
    res = discover_topic_gaps("ancient shipwrecks", recon=recon)
    assert res["status"] == "insufficient data"
    assert res["reason"] == "all_collected_videos_filtered_out"
    assert res["sample_size"] == 0 and res["raw_sample_size"] == 1
    assert res["topic_gaps"] == []
