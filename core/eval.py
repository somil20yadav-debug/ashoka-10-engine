"""
Ashoka-10 Engine (A10) - Backtest & Ablation Evaluation (`a10 eval`)
Compares `full` vs `5_ministry` vs `single_prompt` against real outcomes in `my_videos`
plus token/cost telemetry. Never fabricates signal; recommends strictly from numbers.
"""

import math
import statistics
from typing import Any, Dict, List, Optional

from scipy.stats import spearmanr

from core.config import load_settings
from core.db import get_connection, init_db
from core.engine import Ashoka10Engine
from core.learning import compute_real_outcome_score

MODES = ("full", "5_ministry", "single_prompt")


def _extract_outcome_value(row: Dict[str, Any], metric: str, settings: Dict[str, Any]) -> Optional[float]:
    if metric == "outcome_score":
        return compute_real_outcome_score(row, settings)
    raw = row.get(metric)
    return float(raw) if raw is not None else None


def _evaluate_mode_rows(
    rows: List[Dict[str, Any]],
    metric: str,
    min_n: int,
    settings: Dict[str, Any],
) -> Dict[str, Any]:
    paired: List[tuple] = []
    tokens_list: List[int] = []
    cost_list: List[float] = []

    for r in rows:
        pred = float(r["predicted_score"])
        out_val = _extract_outcome_value(r, metric, settings)
        tokens_list.append(int(r.get("total_tokens") or 0))
        cost_list.append(float(r.get("estimated_cost_usd") or 0.0))
        if out_val is not None:
            paired.append((pred, out_val))

    n = len(paired)
    avg_tokens = round(statistics.mean(tokens_list), 1) if tokens_list else 0.0
    avg_cost = round(statistics.mean(cost_list), 6) if cost_list else 0.0
    total_cost = round(sum(cost_list), 6)

    if n == 0:
        return {
            "status": "insufficient data",
            "sample_size": 0,
            "min_required": min_n,
            "spearman_rho": None,
            "p_value": None,
            "mae": None,
            "rmse": None,
            "avg_tokens": avg_tokens,
            "avg_cost_usd": avg_cost,
            "total_cost_usd": total_cost,
        }

    errors = [abs(p - y) for p, y in paired]
    sq_errors = [(p - y) ** 2 for p, y in paired]
    mae = round(statistics.mean(errors), 2)
    rmse = round(math.sqrt(statistics.mean(sq_errors)), 2)

    if n < min_n:
        return {
            "status": "insufficient data",
            "sample_size": n,
            "min_required": min_n,
            "spearman_rho": None,
            "p_value": None,
            "mae": mae,
            "rmse": rmse,
            "avg_tokens": avg_tokens,
            "avg_cost_usd": avg_cost,
            "total_cost_usd": total_cost,
        }

    xs = [p for p, _ in paired]
    ys = [y for _, y in paired]
    sp = spearmanr(xs, ys)
    rho = float(sp.statistic)
    pval = float(sp.pvalue)

    if math.isnan(rho) or math.isnan(pval):
        return {
            "status": "insufficient variance",
            "sample_size": n,
            "min_required": min_n,
            "spearman_rho": None,
            "p_value": None,
            "mae": mae,
            "rmse": rmse,
            "avg_tokens": avg_tokens,
            "avg_cost_usd": avg_cost,
            "total_cost_usd": total_cost,
        }

    return {
        "status": "ok",
        "sample_size": n,
        "min_required": min_n,
        "spearman_rho": round(rho, 4),
        "p_value": round(pval, 6),
        "mae": mae,
        "rmse": rmse,
        "avg_tokens": avg_tokens,
        "avg_cost_usd": avg_cost,
        "total_cost_usd": total_cost,
    }


def _recommend_from_numbers(
    mode_results: Dict[str, Dict[str, Any]],
    min_n: int,
) -> Dict[str, Any]:
    """Generates a strictly data-backed recommendation without assuming full > baseline."""
    insufficient_modes = [m for m in MODES if mode_results[m]["sample_size"] < min_n]
    if insufficient_modes:
        counts = {m: mode_results[m]["sample_size"] for m in MODES}
        return {
            "decision": "INSUFFICIENT_DATA",
            "recommended_mode": None,
            "reason": (
                f"Cannot recommend from numbers yet: modes {insufficient_modes} have fewer than "
                f"n={min_n} paired outcomes (sample_sizes={counts})."
            ),
        }

    significant = [
        (m, mode_results[m])
        for m in MODES
        if mode_results[m]["spearman_rho"] is not None
        and mode_results[m]["p_value"] is not None
        and mode_results[m]["p_value"] < 0.05
        and mode_results[m]["spearman_rho"] >= 0.20
    ]

    if not significant:
        return {
            "decision": "NO_SIGNAL",
            "recommended_mode": None,
            "reason": (
                "No mode achieved statistically significant positive rank correlation "
                "(rho >= 0.20 and p < 0.05) against real outcomes."
            ),
        }

    best_mode, best_stats = max(significant, key=lambda x: x[1]["spearman_rho"])
    best_rho = best_stats["spearman_rho"]

    # Check if a cheaper mode achieves essentially equivalent signal (within 0.05 rho)
    near_best = [
        (m, st) for m, st in significant if (best_rho - st["spearman_rho"]) <= 0.05
    ]
    chosen_mode, chosen_stats = min(
        near_best,
        key=lambda x: (x[1]["avg_cost_usd"], -x[1]["spearman_rho"]),
    )

    return {
        "decision": "RECOMMENDED_FROM_DATA",
        "recommended_mode": chosen_mode,
        "reason": (
            f"Mode '{chosen_mode}' achieved rho={chosen_stats['spearman_rho']} "
            f"(p={chosen_stats['p_value']}, mae={chosen_stats['mae']}, "
            f"avg_cost=${chosen_stats['avg_cost_usd']:.6f}, n={chosen_stats['sample_size']})."
        ),
    }


def run_eval(
    metric: str = "outcome_score",
    run_missing: bool = False,
    offline_only: bool = False,
    min_sample_size: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Runs backtest and ablation comparison across `full`, `5_ministry`, and `single_prompt`.
    If `run_missing` is True, executes missing modes on existing `my_videos` topics and links
    them by matching video topic so all 3 modes can be compared on the same real outcomes.
    """
    init_db()
    settings = load_settings()
    min_n = max(30, int(min_sample_size or settings.get("learning", {}).get("min_correlation_sample_size", 30)))

    if run_missing:
        with get_connection() as conn:
            video_rows = conn.execute(
                """
                SELECT DISTINCT mv.title
                FROM my_videos mv
                WHERE mv.title IS NOT NULL AND trim(mv.title) != ''
                """
            ).fetchall()
            existing_pairs = {
                (r["topic"].strip().lower(), r["mode"])
                for r in conn.execute("SELECT topic, mode FROM a10_runs").fetchall()
            }

        engine = Ashoka10Engine(offline_only=offline_only)
        for v_row in video_rows:
            title = v_row["title"].strip()
            for mode in MODES:
                if (title.lower(), mode) not in existing_pairs:
                    engine.run_debate(title, offline=offline_only, mode=mode)

    # Pair each mode's a10_runs against my_videos via direct a10_run_id OR exact topic match (for ablation runs)
    mode_results: Dict[str, Dict[str, Any]] = {}
    with get_connection() as conn:
        for mode in MODES:
            rows = conn.execute(
                """
                SELECT ar.id AS run_id, ar.topic, ar.mode, ar.predicted_score,
                       ar.total_tokens, ar.estimated_cost_usd,
                       mv.views, mv.impressions, mv.ctr_percent,
                       mv.avg_view_duration_seconds, mv.retention_30s_percent
                FROM a10_runs ar
                JOIN my_videos mv
                  ON (mv.a10_run_id = ar.id OR lower(trim(mv.title)) = lower(trim(ar.topic)))
                WHERE ar.mode = ?
                  AND ar.predicted_score IS NOT NULL
                """,
                (mode,),
            ).fetchall()
            # Deduplicate by (run_id) in case both id and title match
            seen_run_ids = set()
            unique_rows = []
            for r in rows:
                if r["run_id"] not in seen_run_ids:
                    seen_run_ids.add(r["run_id"])
                    unique_rows.append(dict(r))
            mode_results[mode] = _evaluate_mode_rows(unique_rows, metric=metric, min_n=min_n, settings=settings)

    recommendation = _recommend_from_numbers(mode_results, min_n=min_n)

    return {
        "metric": metric,
        "min_required_sample_size": min_n,
        "ablation": mode_results,
        "recommendation": recommendation,
    }
