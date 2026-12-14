import json

from core import cli
from core.db import get_connection, init_db
from core.engine import Ashoka10Engine
from core.eval import run_eval


def test_single_prompt_and_5_ministry_modes_run_and_log(isolated_paths, capsys):
    assert cli.main(["debate", "Single Prompt Topic", "--single-prompt", "--offline"]) == 0
    capsys.readouterr()

    assert cli.main(["debate", "Five Ministry Topic", "--five-ministry", "--offline"]) == 0
    capsys.readouterr()

    with get_connection() as conn:
        sp = conn.execute("SELECT * FROM a10_runs WHERE mode = 'single_prompt'").fetchall()
        fm = conn.execute("SELECT * FROM a10_runs WHERE mode = '5_ministry'").fetchall()
        assert len(sp) == 1
        assert len(fm) == 1

        # 5-ministry mode writes 5 votes (01, 04, 05, 08, 11); single_prompt writes 1 vote (SP)
        sp_votes = conn.execute(
            "SELECT COUNT(*) FROM ministry_votes WHERE debate_id = (SELECT debate_id FROM a10_runs WHERE mode = 'single_prompt')"
        ).fetchone()[0]
        fm_votes = conn.execute(
            "SELECT COUNT(*) FROM ministry_votes WHERE debate_id = (SELECT debate_id FROM a10_runs WHERE mode = '5_ministry')"
        ).fetchone()[0]
        assert sp_votes == 1
        assert fm_votes == 5


def test_eval_returns_insufficient_data_when_empty_or_under_30(isolated_paths):
    res_empty = run_eval()
    assert res_empty["recommendation"]["decision"] == "INSUFFICIENT_DATA"
    assert res_empty["ablation"]["full"]["sample_size"] == 0


def _seed_ablation_dataset(mode_scores_fn, cost_by_mode):
    init_db()
    with get_connection() as conn:
        for i in range(30):
            true_signal = i + 1
            views = 10000 + true_signal * 2500
            ctr = 3.0 + true_signal * 0.15
            ret30 = 40.0 + true_signal * 0.9
            avd = 180 + true_signal * 5

            conn.execute(
                """
                INSERT INTO my_videos (
                    a10_run_id, video_id, title, published_at, views, impressions,
                    ctr_percent, avg_view_duration_seconds, retention_30s_percent,
                    source_csv, imported_at
                )
                VALUES (NULL, ?, ?, '2026-12-01', ?, 200000, ?, ?, ?, 'ablation.csv', '2026-12-02')
                """,
                (f"ab_vid_{i}", f"Ablation Topic {i}", views, ctr, avd, ret30),
            )
            for mode in ("full", "5_ministry", "single_prompt"):
                pred = mode_scores_fn(mode, i)
                conn.execute(
                    """
                    INSERT INTO a10_runs (
                        debate_id, topic, mode, rubric_version, predicted_score, status,
                        total_tokens, estimated_cost_usd, created_at
                    )
                    VALUES (NULL, ?, ?, '1.0.0', ?, 'REVISE', ?, ?, '2026-12-01 00:00:00')
                    """,
                    (f"Ablation Topic {i}", mode, pred, int(cost_by_mode[mode] * 100000), cost_by_mode[mode]),
                )
        conn.commit()


def test_eval_recommends_cheaper_mode_when_signal_matches(isolated_paths):
    # All 3 modes track outcome identically, but single_prompt costs 10x less -> data picks single_prompt
    _seed_ablation_dataset(
        lambda mode, i: 60 + i,
        {"full": 0.05, "5_ministry": 0.02, "single_prompt": 0.004},
    )
    res = run_eval()
    assert res["recommendation"]["decision"] == "RECOMMENDED_FROM_DATA"
    assert res["recommendation"]["recommended_mode"] == "single_prompt"


def test_eval_recommends_full_when_only_full_has_strong_signal(isolated_paths, capsys):
    # Full tracks signal; 5_ministry & single_prompt are inverted/flat
    _seed_ablation_dataset(
        lambda mode, i: (60 + i) if mode == "full" else (90 - i),
        {"full": 0.05, "5_ministry": 0.02, "single_prompt": 0.004},
    )
    assert cli.main(["eval"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["recommendation"]["decision"] == "RECOMMENDED_FROM_DATA"
    assert out["recommendation"]["recommended_mode"] == "full"


def test_eval_reports_no_signal_when_no_mode_correlates(isolated_paths):
    # Scores are orthogonal / negative relative to outcomes across all modes
    _seed_ablation_dataset(
        lambda mode, i: 90 - i,
        {"full": 0.05, "5_ministry": 0.02, "single_prompt": 0.004},
    )
    res = run_eval()
    assert res["recommendation"]["decision"] == "NO_SIGNAL"
    assert res["recommendation"]["recommended_mode"] is None
