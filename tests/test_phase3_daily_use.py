import json
from pathlib import Path

import pytest

from core import cli
from core.db import get_connection, init_db
from core.discover import discover_topic_gaps
from core.engine import Ashoka10Engine
from core.handoff import confirm_and_write_handoff
from core.linters.cadence import RetentionCadenceAnalyzer


def test_discover_offline_empty_returns_insufficient_data(isolated_paths):
    res = discover_topic_gaps("ancient shipwrecks", offline_only=True)
    assert res["status"] == "insufficient data"
    assert res["sample_size"] == 0
    assert res["topic_gaps"] == []


def test_discover_finds_high_outlier_low_saturation_gaps_with_evidence(isolated_paths, capsys):
    init_db()
    with get_connection() as conn:
        # Cluster 1: high outlier (4.5x), low recent ratio (0/2 recent), moderate views -> QUALIFYING GAP
        conn.execute(
            """
            INSERT INTO competitor_videos (
                video_id, niche_keyword, title, channel_id, channel, views,
                published_at, duration, duration_seconds, channel_median_views,
                outlier_ratio, url, collected_at
            ) VALUES
            ('gap_v1', 'ancient shipwrecks mystery', 'The Antikythera Shipwreck Nobody Explains', 'c1', 'DeepHistory', 450000, '2025-01-10', 'PT12M', 720, 100000, 4.5, 'https://www.youtube.com/watch?v=gap_v1', '2026-12-01'),
            ('gap_v2', 'ancient shipwrecks mystery', 'Ancient Roman Shipwreck Cargo Found Intact', 'c2', 'SeaArchive', 90000, '2025-02-01', 'PT9M', 540, 80000, 1.12, 'https://www.youtube.com/watch?v=gap_v2', '2026-12-01'),
            ('sat_v1', 'ancient shipwrecks recent', 'Titanic Shipwreck Again', 'c3', 'BigDoc', 1200000, '2026-11-25', 'PT20M', 1200, 400000, 3.0, 'https://www.youtube.com/watch?v=sat_v1', '2026-12-01')
            """
        )
        conn.commit()

    exit_code = cli.main(["discover", "--niche", "ancient shipwrecks", "--offline"])
    assert exit_code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok"
    assert len(out["topic_gaps"]) == 1
    gap = out["topic_gaps"][0]
    # v1.3.0: legacy modifier-polluted keywords cluster under the clean topic.
    assert gap["topic_cluster"] == "ancient shipwrecks"
    assert gap["max_outlier_ratio"] == 4.5
    assert gap["evidence"][0]["url"] == "https://www.youtube.com/watch?v=gap_v1"


def test_per_scene_pacing_report_and_split_points():
    script = (
        "[SCENE 1: Opening]\n"
        + " ".join(["word"] * 18) + ", " + " ".join(["word"] * 18) + ".\n\n"
        + "[SCENE 2: Short Cut]\n"
        + "Short punchy line."
    )
    # 120 WPM = 2 words/sec; Scene 1 = 36 words = 18.0s (>15.0s scene limit and >7.5s stretch)
    analyzer = RetentionCadenceAnalyzer(avg_wpm=120.0)
    report = analyzer.analyze_scenes(script)
    assert report["scene_count"] == 2
    assert report["over_limit_scene_count"] == 1

    s1 = report["scenes"][0]
    assert s1["scene_title"].startswith("SCENE 1")
    assert s1["exceeds_scene_limit"] is True
    assert len(s1["over_limit_stretches"]) == 1
    assert len(s1["suggested_split_points"]) >= 1
    assert s1["suggested_split_points"][0]["at_seconds"] > 0

    s2 = report["scenes"][1]
    assert s2["exceeds_scene_limit"] is False
    assert s2["over_limit_stretches"] == []


def test_dossier_summary_first_and_handoff_gate(isolated_paths, capsys):
    engine = Ashoka10Engine(offline_only=True)
    res = engine.run_debate("Dossier Redesign Verification", offline=True)
    dossier_dir = Path(res["archive_path"])

    md_text = (dossier_dir / "DEBATE_TRANSCRIPT.md").read_text(encoding="utf-8")
    idx_summary = md_text.index("ONE-PAGE EXECUTIVE SUMMARY")
    idx_evidence = md_text.index("Top 3 Evidence Points")
    idx_risks = md_text.index("Top Risks")
    idx_packaging = md_text.index("PACKAGING & CREATIVE SPEC")
    idx_transcript = md_text.index("COUNCIL TRANSCRIPT & SCORECARD")
    assert idx_summary < idx_evidence < idx_risks < idx_packaging < idx_transcript

    # Handoff MUST be blocked without explicit YES
    with pytest.raises(PermissionError):
        confirm_and_write_handoff(dossier_dir, "maybe")
    assert not (dossier_dir / "PRODUCTION_HANDOFF.json").exists()

    # CLI confirm --answer NO fails cleanly
    assert cli.main(["confirm", str(dossier_dir), "--answer", "NO"]) == 1
    assert not (dossier_dir / "PRODUCTION_HANDOFF.json").exists()

    # CLI confirm --yes writes machine-readable PRODUCTION_HANDOFF.json and updates DB
    assert cli.main(["confirm", str(dossier_dir), "--yes"]) == 0
    handoff_path = dossier_dir / "PRODUCTION_HANDOFF.json"
    assert handoff_path.exists()
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    assert handoff["approved_by_human"] is True
    assert handoff["boundaries"]["renders_video"] is False
    assert handoff["packaging"]["titles"][0]

    with get_connection() as conn:
        row = conn.execute(
            "SELECT human_confirmed, handoff_path FROM debates WHERE archive_folder = ?",
            (str(dossier_dir),),
        ).fetchone()
        assert row["human_confirmed"] == 1
        assert row["handoff_path"] == str(handoff_path)
