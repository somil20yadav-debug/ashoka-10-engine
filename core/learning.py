"""
Ashoka-10 Engine (A10) - Learning Loop Subsystem (Phase 4)
- Imports YouTube Studio CSV exports into `my_videos` linked to `a10_runs`
- Generates per-video post-mortem reports (predicted score vs real outcome)
- Computes Spearman correlation (strictly 'insufficient data' under n=30)
- Proposes rubric recalibrations as a NEW rubric version (never auto-applied; requires explicit YES approval)
"""

import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from scipy.stats import spearmanr

from core.config import (
    clear_config_cache,
    get_default_user_id,
    get_default_workspace_id,
    get_rubric_path,
    load_rubric,
    load_settings,
)
from core.db import get_connection, init_db


def _parse_int(val: Any, default: int = 0) -> int:
    if val is None:
        return default
    s = str(val).strip().replace(",", "")
    if not s or s in ("-", "--", "N/A"):
        return default
    try:
        return int(float(s))
    except ValueError:
        return default


def _parse_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "").rstrip("%")
    if not s or s in ("-", "--", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_duration_seconds(val: Any) -> Optional[int]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A"):
        return None
    if ":" in s:
        parts = [int(p) for p in s.split(":") if p.isdigit()]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _pick(row_lower: Dict[str, str], candidates: List[str]) -> Optional[str]:
    for key in candidates:
        if key in row_lower and str(row_lower[key]).strip() != "":
            return row_lower[key]
    return None


def import_studio_csv(
    csv_path: Path,
    default_a10_run_id: Optional[int] = None,
    workspace_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Imports YouTube Studio export CSV into `my_videos`, linking to `a10_runs` via:
    1) CSV `a10_run_id` / `run_id` column,
    2) `default_a10_run_id` argument, or
    3) exact case-insensitive topic match in `a10_runs`.
    Never fabricates a link if none matches.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    eff_workspace = workspace_id or get_default_workspace_id()
    eff_user = user_id or get_default_user_id()
    init_db()
    now_iso = datetime.now(timezone.utc).isoformat()
    imported = 0
    matched = 0
    unmatched = 0

    with get_connection() as conn:
        runs_by_topic = {
            row["topic"].strip().lower(): row["id"]
            for row in conn.execute("SELECT id, topic FROM a10_runs").fetchall()
        }
        valid_run_ids = {row["id"] for row in conn.execute("SELECT id FROM a10_runs").fetchall()}

        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for raw_row in reader:
                row_l = {str(k).strip().lower(): v for k, v in raw_row.items() if k is not None}
                title = (_pick(row_l, ["video title", "title"]) or "").strip()
                if not title:
                    title = (_pick(row_l, ["content"]) or "").strip()
                vid_keys = ["video_id", "video id", "content_id", "video"]
                if "video title" in row_l or "title" in row_l:
                    vid_keys.append("content")
                video_id = (_pick(row_l, vid_keys) or "").strip() or None
                if not title or title.lower() == "total":
                    continue
                if video_id and video_id.lower() == "total":
                    continue

                run_id_raw = _pick(row_l, ["a10_run_id", "run_id"])
                run_id: Optional[int] = None
                if run_id_raw is not None:
                    cand = _parse_int(run_id_raw, default=0)
                    if cand in valid_run_ids:
                        run_id = cand
                if run_id is None and default_a10_run_id in valid_run_ids:
                    run_id = default_a10_run_id
                if run_id is None:
                    run_id = runs_by_topic.get(title.lower())

                views = _parse_int(_pick(row_l, ["views", "view_count"]))
                impressions = _parse_int(_pick(row_l, ["impressions", "thumbnail impressions"]))
                ctr = _parse_float(
                    _pick(
                        row_l,
                        [
                            "impressions click-through rate (%)",
                            "thumbnail click-through rate (%)",
                            "ctr",
                            "ctr_percent",
                            "ctr (%)",
                        ],
                    )
                )
                avd = _parse_duration_seconds(
                    _pick(row_l, ["average view duration", "avg_view_duration_seconds", "avd_seconds", "avd"])
                )
                ret30 = _parse_float(
                    _pick(row_l, ["30s retention", "retention_30s_percent", "retention at 0:30 (%)", "retention_30s"])
                )
                published_at = (_pick(row_l, ["video publish time", "published_at", "published"]) or "").strip() or None

                if video_id:
                    conn.execute(
                        """
                        INSERT INTO my_videos (
                            a10_run_id, video_id, title, published_at, views, impressions,
                            ctr_percent, avg_view_duration_seconds, retention_30s_percent,
                            source_csv, imported_at, workspace_id, user_id
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(video_id) DO UPDATE SET
                            a10_run_id=COALESCE(excluded.a10_run_id, my_videos.a10_run_id),
                            title=excluded.title,
                            views=excluded.views,
                            impressions=excluded.impressions,
                            ctr_percent=excluded.ctr_percent,
                            avg_view_duration_seconds=excluded.avg_view_duration_seconds,
                            retention_30s_percent=excluded.retention_30s_percent,
                            source_csv=excluded.source_csv,
                            imported_at=excluded.imported_at,
                            workspace_id=excluded.workspace_id,
                            user_id=excluded.user_id
                        """,
                        (
                            run_id,
                            video_id,
                            title,
                            published_at,
                            views,
                            impressions,
                            ctr,
                            avd,
                            ret30,
                            path.name,
                            now_iso,
                            eff_workspace,
                            eff_user,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO my_videos (
                            a10_run_id, video_id, title, published_at, views, impressions,
                            ctr_percent, avg_view_duration_seconds, retention_30s_percent,
                            source_csv, imported_at, workspace_id, user_id
                        )
                        VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_id, title, published_at, views, impressions,
                            ctr, avd, ret30, path.name, now_iso, eff_workspace, eff_user,
                        ),
                    )
                imported += 1
                if run_id is not None:
                    matched += 1
                else:
                    unmatched += 1
        conn.commit()

    return {
        "status": "ok",
        "imported_count": imported,
        "matched_run_count": matched,
        "unmatched_count": unmatched,
        "source_csv": str(path),
    }


def compute_real_outcome_score(video_row: Dict[str, Any], settings: Optional[Dict[str, Any]] = None) -> Optional[float]:
    """
    Computes a transparent 0-100 composite outcome score against configured benchmarks.
    Returns None if all outcome metrics are missing.
    """
    cfg = (settings or load_settings()).get("learning", {}).get("outcome_benchmarks", {})
    t_ctr = float(cfg.get("target_ctr_percent", 6.0))
    t_ret = float(cfg.get("target_retention_30s_percent", 65.0))
    t_avd = float(cfg.get("target_avd_seconds", 300))
    t_views = float(cfg.get("target_views", 50000))

    parts: List[float] = []
    if video_row.get("ctr_percent") is not None and t_ctr > 0:
        parts.append(min(100.0, (float(video_row["ctr_percent"]) / t_ctr) * 75.0))
    if video_row.get("retention_30s_percent") is not None and t_ret > 0:
        parts.append(min(100.0, (float(video_row["retention_30s_percent"]) / t_ret) * 75.0))
    if video_row.get("avg_view_duration_seconds") is not None and t_avd > 0:
        parts.append(min(100.0, (float(video_row["avg_view_duration_seconds"]) / t_avd) * 75.0))
    if video_row.get("views") is not None and t_views > 0:
        parts.append(min(100.0, (float(video_row["views"]) / t_views) * 75.0))

    if not parts:
        return None
    return round(sum(parts) / len(parts), 2)


def generate_post_mortem(my_video_id_or_youtube_id: Any) -> Dict[str, Any]:
    """Generates a predicted-vs-real post-mortem report for a single video."""
    init_db()
    settings = load_settings()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT mv.*, ar.topic AS run_topic, ar.predicted_score, ar.rubric_version,
                   ar.status AS predicted_verdict, ar.debate_id
            FROM my_videos mv
            LEFT JOIN a10_runs ar ON mv.a10_run_id = ar.id
            WHERE mv.id = ? OR mv.video_id = ?
            LIMIT 1
            """,
            (str(my_video_id_or_youtube_id), str(my_video_id_or_youtube_id)),
        ).fetchone()

    if not row:
        return {"status": "insufficient data", "reason": "video_not_found", "sample_size": 0}

    d = dict(row)
    if d.get("a10_run_id") is None or d.get("predicted_score") is None:
        return {
            "status": "insufficient data",
            "reason": "video_not_linked_to_a10_run",
            "video_id": d.get("video_id"),
            "title": d.get("title"),
            "sample_size": 0,
        }

    outcome_score = compute_real_outcome_score(d, settings)
    if outcome_score is None:
        return {
            "status": "insufficient data",
            "reason": "no_outcome_metrics",
            "video_id": d.get("video_id"),
            "title": d.get("title"),
            "sample_size": 0,
        }

    predicted = float(d["predicted_score"])
    delta = round(outcome_score - predicted, 2)
    tier = "ALIGNED" if abs(delta) <= 10 else ("EXCEEDED" if delta > 10 else "UNDERPERFORMED")

    return {
        "status": "ok",
        "my_video_id": d["id"],
        "video_id": d.get("video_id"),
        "a10_run_id": d["a10_run_id"],
        "title": d["title"],
        "rubric_version": d.get("rubric_version"),
        "predicted_verdict": d.get("predicted_verdict"),
        "predicted_score": predicted,
        "real_outcome_score": outcome_score,
        "score_delta": delta,
        "performance_tier": tier,
        "real_metrics": {
            "views": d.get("views"),
            "impressions": d.get("impressions"),
            "ctr_percent": d.get("ctr_percent"),
            "avg_view_duration_seconds": d.get("avg_view_duration_seconds"),
            "retention_30s_percent": d.get("retention_30s_percent"),
        },
        "benchmark_note": settings.get("learning", {}).get("outcome_benchmarks", {}).get("note", ""),
    }


def generate_all_post_mortems() -> Dict[str, Any]:
    init_db()
    with get_connection() as conn:
        ids = [row["id"] for row in conn.execute("SELECT id FROM my_videos ORDER BY id ASC").fetchall()]
    reports = [generate_post_mortem(vid) for vid in ids]
    return {"total_videos": len(ids), "reports": reports}


def compute_score_correlation(metric: str = "outcome_score") -> Dict[str, Any]:
    """
    Computes Spearman rank correlation between predicted A10 score and real outcome.
    Strictly returns 'insufficient data' under n=30.
    """
    init_db()
    settings = load_settings()
    min_n = max(30, int(settings.get("learning", {}).get("min_correlation_sample_size", 30)))

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT mv.*, ar.predicted_score
            FROM my_videos mv
            JOIN a10_runs ar ON mv.a10_run_id = ar.id
            WHERE ar.predicted_score IS NOT NULL
            """
        ).fetchall()

    pairs: List[tuple] = []
    for r in rows:
        d = dict(r)
        pred = float(d["predicted_score"])
        if metric == "outcome_score":
            val = compute_real_outcome_score(d, settings)
        else:
            raw = d.get(metric)
            val = float(raw) if raw is not None else None
        if val is not None:
            pairs.append((pred, val))

    n = len(pairs)
    if n < min_n:
        return {
            "status": "insufficient data",
            "metric": metric,
            "sample_size": n,
            "min_required": min_n,
            "spearman_rho": None,
            "p_value": None,
        }

    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    res = spearmanr(xs, ys)
    rho = float(res.statistic)
    pval = float(res.pvalue)

    if math.isnan(rho) or math.isnan(pval):
        return {
            "status": "insufficient variance",
            "metric": metric,
            "sample_size": n,
            "min_required": min_n,
            "spearman_rho": None,
            "p_value": None,
        }

    return {
        "status": "ok",
        "metric": metric,
        "sample_size": n,
        "min_required": min_n,
        "spearman_rho": round(rho, 4),
        "p_value": round(pval, 6),
    }


def _bump_minor_version(version_str: str) -> str:
    parts = [int(p) if p.isdigit() else 0 for p in version_str.split(".")]
    while len(parts) < 3:
        parts.append(0)
    return f"{parts[0]}.{parts[1] + 1}.0"


def propose_rubric_recalibration(min_sample_size: Optional[int] = None) -> Dict[str, Any]:
    """
    Proposes a NEW rubric version with old vs new weights backed by Spearman evidence.
    NEVER auto-applies; requires explicit user approval and minimum n >= 30.
    """
    init_db()
    settings = load_settings()
    rubric = load_rubric()
    min_n = max(
        30,
        int(
            min_sample_size
            if min_sample_size is not None
            else settings.get("learning", {}).get("min_recalibration_sample_size", 30)
        ),
    )

    corr = compute_score_correlation(metric="outcome_score")
    n = corr["sample_size"]
    if n < min_n:
        return {
            "status": "insufficient data",
            "sample_size": n,
            "min_required": min_n,
            "auto_applied": False,
            "message": f"Recalibration requires at least {min_n} linked videos with outcomes (found n={n}).",
        }

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT mv.*, ar.debate_id, ar.predicted_score
            FROM my_videos mv
            JOIN a10_runs ar ON mv.a10_run_id = ar.id
            WHERE ar.debate_id IS NOT NULL
            """
        ).fetchall()

        dim_evidence: Dict[str, Dict[str, Any]] = {}
        old_weights = {d["name"]: int(d["weight"]) for d in rubric["dimensions"]}
        raw_adjustments: Dict[str, int] = {name: 0 for name in old_weights}

        for dim_name in old_weights:
            dx: List[float] = []
            dy: List[float] = []
            for r in rows:
                d = dict(r)
                out_s = compute_real_outcome_score(d, settings)
                if out_s is None:
                    continue
                sc = conn.execute(
                    "SELECT weight, awarded FROM scorecards WHERE debate_id = ? AND dimension = ?",
                    (d["debate_id"], dim_name),
                ).fetchone()
                if sc and sc["weight"] > 0:
                    dx.append((sc["awarded"] / sc["weight"]) * 100.0)
                    dy.append(out_s)
            if len(dx) >= min_n:
                sp = spearmanr(dx, dy)
                rho = 0.0 if math.isnan(sp.statistic) else float(sp.statistic)
                pval = 1.0 if math.isnan(sp.pvalue) else float(sp.pvalue)
                dim_evidence[dim_name] = {"sample_size": len(dx), "spearman_rho": round(rho, 4), "p_value": round(pval, 6)}
                if rho >= 0.3:
                    raw_adjustments[dim_name] = 2
                elif rho <= -0.1:
                    raw_adjustments[dim_name] = -2
            else:
                dim_evidence[dim_name] = {"sample_size": len(dx), "spearman_rho": None, "note": "insufficient dimension rows"}

    # Build proposed weights summing strictly to 100
    new_weights = {k: max(5, old_weights[k] + raw_adjustments[k]) for k in old_weights}
    diff = 100 - sum(new_weights.values())
    if diff != 0:
        # Adjust the largest weight dimension to preserve sum == 100
        anchor = max(new_weights.keys(), key=lambda k: new_weights[k])
        new_weights[anchor] = max(5, new_weights[anchor] + diff)

    proposed_version = _bump_minor_version(rubric["version"])
    proposal_payload = {
        "base_rubric_version": rubric["version"],
        "proposed_version": proposed_version,
        "sample_size": n,
        "overall_correlation": corr,
        "old_weights": old_weights,
        "new_weights": new_weights,
        "dimension_evidence": dim_evidence,
    }

    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO rubric_proposals (
                base_rubric_version, proposed_version, sample_size,
                spearman_rho, spearman_p_value, proposal_json, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'PENDING_APPROVAL', ?)
            """,
            (
                rubric["version"],
                proposed_version,
                n,
                corr.get("spearman_rho"),
                corr.get("p_value"),
                json.dumps(proposal_payload),
                now_iso,
            ),
        )
        proposal_id = cur.lastrowid
        conn.commit()

    return {
        "status": "PROPOSED_PENDING_APPROVAL",
        "proposal_id": proposal_id,
        "auto_applied": False,
        **proposal_payload,
    }


def approve_rubric_proposal(
    proposal_id: int,
    approval_text: str,
    rubric_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Applies a pending rubric recalibration proposal ONLY after explicit 'YES' approval."""
    if (approval_text or "").strip().upper() != "YES":
        raise PermissionError("Rubric recalibration requires explicit 'YES' approval.")

    init_db()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM rubric_proposals WHERE id = ?", (proposal_id,)).fetchone()
        if not row:
            raise ValueError(f"Rubric proposal id={proposal_id} not found.")
        if row["status"] == "APPROVED":
            return {"status": "ALREADY_APPROVED", "proposal_id": proposal_id, "version": row["proposed_version"]}

        payload = json.loads(row["proposal_json"])
        new_weights = payload["new_weights"]
        proposed_version = payload["proposed_version"]

        target_path = Path(rubric_path) if rubric_path else get_rubric_path()
        rubric = load_rubric()
        rubric["version"] = proposed_version
        for dim in rubric["dimensions"]:
            if dim["name"] in new_weights:
                dim["weight"] = int(new_weights[dim["name"]])

        with open(target_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(rubric, f, sort_keys=False, allow_unicode=True)

        clear_config_cache()
        conn.execute(
            "UPDATE rubric_proposals SET status = 'APPROVED', approved_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), proposal_id),
        )
        conn.commit()

    return {
        "status": "APPROVED_AND_APPLIED",
        "proposal_id": proposal_id,
        "new_rubric_version": proposed_version,
        "new_weights": new_weights,
    }
