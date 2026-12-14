import csv
import json
import shutil
from pathlib import Path

import pytest

from core import cli
from core.config import clear_config_cache, load_rubric
from core.db import get_connection, init_db
from core.engine import Ashoka10Engine
from core.learning import (
    approve_rubric_proposal,
    compute_score_correlation,
    generate_post_mortem,
    import_studio_csv,
    propose_rubric_recalibration,
)


def _seed_linked_runs_and_videos(n: int, positive_signal: bool = True) -> None:
    init_db()
    rubric = load_rubric()
    with get_connection() as conn:
        for i in range(n):
            score = 60 + (i % 35)
            cur = conn.execute(
                """
                INSERT INTO debates (topic, created_at, status, total_score, winning_angle, archive_folder, rubric_version)
                VALUES (?, '2026-12-01 00:00', 'REVISE', ?, 'Angle', 'records/x', ?)
                """,
                (f"Topic {i}", score, rubric["version"]),
            )
            debate_id = cur.lastrowid
            for dim in rubric["dimensions"]:
                awarded = round((score / 100.0) * dim["weight"])
                conn.execute(
                    "INSERT INTO scorecards (debate_id, dimension, weight, awarded) VALUES (?, ?, ?, ?)",
                    (debate_id, dim["name"], dim["weight"], awarded),
                )
            run_cur = conn.execute(
                """
                INSERT INTO a10_runs (debate_id, topic, mode, rubric_version, predicted_score, status, created_at)
                VALUES (?, ?, 'full', ?, ?, 'REVISE', '2026-12-01 00:00:00')
                """,
                (debate_id, f"Topic {i}", rubric["version"], score),
            )
            run_id = run_cur.lastrowid

            # Correlated outcome metrics when positive_signal is True
            rank_val = i % 35
            views = 10000 + rank_val * 2000 if positive_signal else 20000
            ctr = 3.0 + rank_val * 0.15 if positive_signal else 4.5
            ret30 = 40.0 + rank_val * 0.9 if positive_signal else 55.0
            avd = 180 + rank_val * 5 if positive_signal else 240

            conn.execute(
                """
                INSERT INTO my_videos (
                    a10_run_id, video_id, title, published_at, views, impressions,
                    ctr_percent, avg_view_duration_seconds, retention_30s_percent,
                    source_csv, imported_at
                )
                VALUES (?, ?, ?, '2026-12-02', ?, 200000, ?, ?, ?, 'seed.csv', '2026-12-03')
                """,
                (run_id, f"yt_{i}", f"Topic {i}", views, ctr, avd, ret30),
            )
        conn.commit()


def test_csv_importer_and_post_mortem(isolated_paths, tmp_path, capsys):
    engine = Ashoka10Engine(offline_only=True)
    res = engine.run_debate("Nalanda Archive Mystery", offline=True)
    run_id = res["a10_run_id"]

    csv_file = tmp_path / "studio_export.csv"
    with open(csv_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Video ID", "Video title", "Views", "Impressions",
            "Impressions click-through rate (%)", "Average view duration", "30s retention",
        ])
        writer.writerow(["Total", "Total", "99999", "999999", "5.0%", "0:04:00", "60%"])
        writer.writerow(["vid_nalanda", "Nalanda Archive Mystery", "48,000", "500,000", "6.2%", "0:05:10", "68.5%"])
        writer.writerow(["vid_unlinked", "Some Unmatched Video", "1,200", "15,000", "3.1%", "2:15", "45.0%"])

    capsys.readouterr()
    assert cli.main(["import-csv", str(csv_file)]) == 0
    imp = json.loads(capsys.readouterr().out)
    assert imp["imported_count"] == 2
    assert imp["matched_run_count"] == 1
    assert imp["unmatched_count"] == 1

    pm_linked = generate_post_mortem("vid_nalanda")
    assert pm_linked["status"] == "ok"
    assert pm_linked["a10_run_id"] == run_id
    assert pm_linked["real_metrics"]["avg_view_duration_seconds"] == 310
    assert pm_linked["real_metrics"]["ctr_percent"] == 6.2

    pm_unlinked = generate_post_mortem("vid_unlinked")
    assert pm_unlinked["status"] == "insufficient data"
    assert pm_unlinked["reason"] == "video_not_linked_to_a10_run"


def test_correlation_and_recalibration_insufficient_under_30(isolated_paths):
    _seed_linked_runs_and_videos(29)
    corr = compute_score_correlation()
    assert corr["status"] == "insufficient data"
    assert corr["sample_size"] == 29
    assert corr["min_required"] == 30
    assert corr["spearman_rho"] is None

    recal = propose_rubric_recalibration()
    assert recal["status"] == "insufficient data"
    assert recal["sample_size"] == 29
    assert recal["auto_applied"] is False


def test_correlation_and_approval_gated_recalibration_at_30(isolated_paths, tmp_path, monkeypatch):
    # Copy rubric.yaml to temp path so approval never mutates repo config
    repo_rubric = Path(__file__).resolve().parent.parent / "config" / "rubric.yaml"
    tmp_rubric = tmp_path / "rubric.yaml"
    shutil.copyfile(repo_rubric, tmp_rubric)
    monkeypatch.setenv("A10_RUBRIC_PATH", str(tmp_rubric))
    clear_config_cache()

    _seed_linked_runs_and_videos(30, positive_signal=True)
    corr = compute_score_correlation()
    assert corr["status"] == "ok"
    assert corr["sample_size"] == 30
    assert corr["spearman_rho"] > 0.8

    proposal = propose_rubric_recalibration()
    assert proposal["status"] == "PROPOSED_PENDING_APPROVAL"
    assert proposal["auto_applied"] is False
    assert proposal["proposed_version"] == "1.1.0"
    assert sum(proposal["new_weights"].values()) == 100
    assert load_rubric()["version"] == "1.0.0"  # Still unchanged until explicit approval

    with pytest.raises(PermissionError):
        approve_rubric_proposal(proposal["proposal_id"], "nope", rubric_path=tmp_rubric)
    assert load_rubric()["version"] == "1.0.0"

    approved = approve_rubric_proposal(proposal["proposal_id"], "YES", rubric_path=tmp_rubric)
    assert approved["status"] == "APPROVED_AND_APPLIED"
    assert load_rubric()["version"] == "1.1.0"
    assert sum(d["weight"] for d in load_rubric()["dimensions"]) == 100


def test_real_youtube_studio_table_data_headers(isolated_paths, tmp_path):
    csv_file = tmp_path / "Table data.csv"
    with open(csv_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Content", "Video title", "Video publish time", "Duration",
            "Average view duration", "Views", "Thumbnail impressions", "Thumbnail click-through rate (%)",
        ])
        writer.writerow(["Total", "", "", "", "0:00:28", "2458", "7217", "1.8"])
        writer.writerow(["eXehvUQ4w9U", "The Viking Sword Mystery: Half Were Fakes", "Nov 1, 2026", "297", "0:02:13", "62", "2189", "1.42"])

    res = import_studio_csv(csv_file)
    assert res["imported_count"] == 1
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM my_videos WHERE video_id = 'eXehvUQ4w9U'").fetchone()
        assert row is not None
        assert row["impressions"] == 2189
        assert row["ctr_percent"] == 1.42
        assert row["avg_view_duration_seconds"] == 133
        assert row["views"] == 62
