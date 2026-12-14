import pytest

from core.linters.cadence import RetentionCadenceAnalyzer


def test_empty_script_returns_insufficient_text():
    analyzer = RetentionCadenceAnalyzer()
    res = analyzer.analyze_script("   ")
    assert res["total_word_count"] == 0
    assert res["estimated_duration_sec"] == 0.0
    assert res["pacing_rating"] == "INSUFFICIENT_TEXT"
    assert "rule of thumb" in res["heuristic_note"].lower()


def test_invalid_wpm_raises():
    with pytest.raises(ValueError):
        RetentionCadenceAnalyzer(avg_wpm=0)


def test_cumulative_timestamps_and_danger_zones():
    # At 120 WPM (2 words/sec), 7.5s limit = 15 words.
    analyzer = RetentionCadenceAnalyzer(avg_wpm=120.0)
    s1 = " ".join(["word"] * 16) + "."  # 8.0s -> danger zone + cue at 8.0s
    s2 = " ".join(["word"] * 16) + "."  # 8.0s -> danger zone + cue at 16.0s (cumulative!)
    res = analyzer.analyze_script(f"{s1} {s2}")

    assert res["total_word_count"] == 32
    assert res["estimated_duration_sec"] == 16.0
    assert res["danger_zone_count"] == 2
    assert res["pacing_rating"] == "MODERATE - CUT CUES REQUIRED"
    assert "[CUE @ 8.0s:" in res["annotated_script_with_cues"]
    assert "[CUE @ 16.0s:" in res["annotated_script_with_cues"]
