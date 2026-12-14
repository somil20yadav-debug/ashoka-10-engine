"""
Ashoka-10 Engine (A10) - Structured Evidence Layer
Provides:
- Outlier detection (views / channel_median_views)
- Title pattern mining (length, numbers, structure, rule-of-thumb power words)
- Saturation vs demand evaluation
- Comment question mining
- Scoped evidence slicing per ministry
- Young Viewer evidence citation verification
"""

import re
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.config import load_settings
from core.youtube_recon import YouTubeCompetitorRecon

STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "on", "for", "with", "that", "this", "it", "and", "or", "as", "at",
    "by", "from", "you", "they", "we", "i", "did", "do", "does", "why", "how",
    "what", "who", "when", "where", "can", "could", "would", "should", "not",
}


def detect_outliers(
    videos: List[Dict[str, Any]],
    threshold: Optional[float] = None,
) -> Dict[str, Any]:
    ev_cfg = load_settings().get("youtube_recon", {}).get("evidence", {})
    ratio_thresh = float(threshold if threshold is not None else ev_cfg.get("outlier_ratio_threshold", 2.0))

    if not videos:
        return {
            "status": "insufficient data",
            "sample_size": 0,
            "valid_ratio_count": 0,
            "outlier_threshold": ratio_thresh,
            "outlier_count": 0,
            "outliers": [],
        }

    with_ratios = [v for v in videos if v.get("outlier_ratio") is not None]
    if not with_ratios:
        return {
            "status": "insufficient data",
            "sample_size": len(videos),
            "valid_ratio_count": 0,
            "outlier_threshold": ratio_thresh,
            "outlier_count": 0,
            "outliers": [],
            "reason": "no_channel_median_views_available",
        }

    outliers = sorted(
        [v for v in with_ratios if float(v["outlier_ratio"]) >= ratio_thresh],
        key=lambda x: float(x["outlier_ratio"]),
        reverse=True,
    )
    return {
        "status": "ok",
        "sample_size": len(videos),
        "valid_ratio_count": len(with_ratios),
        "outlier_threshold": ratio_thresh,
        "outlier_count": len(outliers),
        "outliers": [
            {
                "video_id": v.get("video_id"),
                "url": v.get("url"),
                "title": v.get("title"),
                "channel": v.get("channel"),
                "views": v.get("views"),
                "channel_median_views": v.get("channel_median_views"),
                "outlier_ratio": v.get("outlier_ratio"),
            }
            for v in outliers
        ],
    }


def _classify_title_structure(title: str) -> str:
    t = title.strip()
    low = t.lower()
    if "?" in t:
        return "question"
    if ":" in t or "//" in t or " - " in t:
        return "colon_or_split"
    if low.startswith(("how ", "why ", "what ", "who ", "when ")):
        return "how_why_what"
    if re.search(r"^\d+\b|\btop\s+\d+\b", low):
        return "numbered_list"
    return "statement"


def mine_title_patterns(
    videos: List[Dict[str, Any]],
    outlier_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    if not videos:
        return {"status": "insufficient data", "sample_size": 0}

    ev_cfg = load_settings().get("youtube_recon", {}).get("evidence", {})
    power_words = [w.lower() for w in ev_cfg.get("power_words", [])]
    pw_note = ev_cfg.get(
        "power_words_note",
        "Rule-of-thumb keyword list; correlation with CTR is not guaranteed.",
    )
    ratio_thresh = float(
        outlier_threshold if outlier_threshold is not None else ev_cfg.get("outlier_ratio_threshold", 2.0)
    )

    titles = [str(v.get("title", "")).strip() for v in videos if str(v.get("title", "")).strip()]
    if not titles:
        return {"status": "insufficient data", "sample_size": 0}

    char_lengths = [len(t) for t in titles]
    word_counts = [len(t.split()) for t in titles]
    has_number_count = sum(1 for t in titles if re.search(r"\d", t))
    structures = Counter(_classify_title_structure(t) for t in titles)

    pw_counter: Counter = Counter()
    for t in titles:
        tokens = set(re.findall(r"[a-z]+", t.lower()))
        for pw in power_words:
            if pw in tokens:
                pw_counter[pw] += 1

    outlier_titles = [
        v for v in videos if v.get("outlier_ratio") is not None and float(v["outlier_ratio"]) >= ratio_thresh
    ]
    baseline_titles = [
        v for v in videos if v.get("outlier_ratio") is not None and float(v["outlier_ratio"]) < ratio_thresh
    ]

    comparison: Dict[str, Any] = {"status": "insufficient data", "outlier_n": len(outlier_titles), "baseline_n": len(baseline_titles)}
    if outlier_titles and baseline_titles:
        comparison = {
            "status": "ok",
            "outlier_n": len(outlier_titles),
            "baseline_n": len(baseline_titles),
            "outlier_avg_chars": round(statistics.mean(len(v["title"]) for v in outlier_titles), 1),
            "baseline_avg_chars": round(statistics.mean(len(v["title"]) for v in baseline_titles), 1),
            "outlier_number_rate": round(
                sum(1 for v in outlier_titles if re.search(r"\d", v["title"])) / len(outlier_titles), 2
            ),
            "baseline_number_rate": round(
                sum(1 for v in baseline_titles if re.search(r"\d", v["title"])) / len(baseline_titles), 2
            ),
        }

    return {
        "status": "ok",
        "sample_size": len(titles),
        "avg_char_length": round(statistics.mean(char_lengths), 1),
        "median_char_length": round(statistics.median(char_lengths), 1),
        "avg_word_count": round(statistics.mean(word_counts), 1),
        "contains_number_count": has_number_count,
        "contains_number_rate": round(has_number_count / len(titles), 2),
        "structure_distribution": dict(structures),
        "power_word_hits": dict(pw_counter.most_common(10)),
        "power_words_note": pw_note,
        "outlier_vs_baseline": comparison,
    }


def check_saturation_vs_demand(
    videos: List[Dict[str, Any]],
    outlier_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    cfg = load_settings().get("youtube_recon", {})
    ev_cfg = cfg.get("evidence", {})
    sat_cfg = cfg.get("saturation_thresholds", {})

    min_sample = int(ev_cfg.get("min_sample_size", 3))
    ratio_thresh = float(
        outlier_threshold if outlier_threshold is not None else ev_cfg.get("outlier_ratio_threshold", 2.0)
    )
    high_views = int(sat_cfg.get("high_avg_views", 500000))
    med_views = int(sat_cfg.get("medium_avg_views", 80000))

    if len(videos) < min_sample:
        return {
            "status": "insufficient data",
            "sample_size": len(videos),
            "min_required": min_sample,
        }

    views_list = [int(v.get("views", 0)) for v in videos]
    median_views = float(statistics.median(views_list))
    mean_views = round(statistics.mean(views_list), 1)
    unique_channels = len({v.get("channel") for v in videos if v.get("channel")})

    cutoff_90d = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
    recent_90d_count = sum(1 for v in videos if (v.get("published_at") or "") >= cutoff_90d)

    with_ratios = [v for v in videos if v.get("outlier_ratio") is not None]
    outliers = [v for v in with_ratios if float(v["outlier_ratio"]) >= ratio_thresh]
    outlier_rate = round(len(outliers) / len(with_ratios), 2) if with_ratios else None

    if median_views >= high_views and (outlier_rate is None or outlier_rate < 0.2):
        assessment = "SATURATED_HIGH_COMPETITION"
    elif outliers and recent_90d_count <= max(1, len(videos) // 2):
        assessment = "HIGH_DEMAND_OPPORTUNITY"
    elif median_views >= med_views:
        assessment = "MODERATE_DEMAND_COMPETITIVE"
    else:
        assessment = "LOW_DEMAND_OR_NICHE"

    return {
        "status": "ok",
        "sample_size": len(videos),
        "unique_channels": unique_channels,
        "median_views": median_views,
        "mean_views": mean_views,
        "max_views": max(views_list),
        "recent_90d_count": recent_90d_count,
        "valid_ratio_count": len(with_ratios),
        "outlier_count": len(outliers),
        "outlier_rate": outlier_rate,
        "assessment": assessment,
    }


def mine_repeated_questions(
    comment_batches: List[Dict[str, Any]],
    min_frequency: Optional[int] = None,
) -> Dict[str, Any]:
    ev_cfg = load_settings().get("youtube_recon", {}).get("evidence", {})
    min_freq = int(min_frequency if min_frequency is not None else ev_cfg.get("min_question_frequency", 2))

    total_comments = 0
    clusters: Dict[str, Dict[str, Any]] = {}

    for batch in comment_batches:
        vid = batch.get("video_id", "")
        for c in batch.get("comments", []):
            total_comments += 1
            text = (c.get("text") or "").strip()
            for part in re.split(r"(?<=[?!.])\s+|\n+", text):
                q = part.strip()
                if not q:
                    continue
                is_q = q.endswith("?") or bool(re.match(r"^(why|how|what|who|when|where)\b", q, re.IGNORECASE))
                if not is_q or len(q) < 10:
                    continue
                tokens = [
                    w for w in re.findall(r"[a-z0-9]+", q.lower())
                    if w not in STOPWORDS and len(w) > 2
                ]
                if not tokens:
                    continue
                key = " ".join(sorted(set(tokens))[:4])
                if key not in clusters:
                    clusters[key] = {
                        "key": key,
                        "representative_question": q,
                        "count": 0,
                        "sample_video_ids": [],
                    }
                clusters[key]["count"] += 1
                if vid and vid not in clusters[key]["sample_video_ids"]:
                    clusters[key]["sample_video_ids"].append(vid)

    if total_comments == 0:
        return {
            "status": "insufficient data",
            "sample_size": 0,
            "repeated_questions": [],
        }

    repeated = sorted(
        [c for c in clusters.values() if c["count"] >= min_freq],
        key=lambda x: x["count"],
        reverse=True,
    )
    return {
        "status": "ok" if repeated else "no_repeated_questions_found",
        "sample_size": total_comments,
        "min_frequency": min_freq,
        "repeated_questions": repeated[:10],
    }


def build_evidence_bundle(
    topic: str,
    niche_keywords: Optional[str] = None,
    script_text: Optional[str] = None,
    offline_only: bool = False,
    recon: Optional[YouTubeCompetitorRecon] = None,
    policy_scan: Optional[Dict[str, Any]] = None,
    cadence: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Builds the structured JSON evidence bundle for a debate or discovery check."""
    query = niche_keywords or topic
    recon_client = recon or YouTubeCompetitorRecon()
    collected = recon_client.collect_competitor_videos(query, offline_only=offline_only, save_to_db=True)
    videos = collected.get("videos", [])

    outliers = detect_outliers(videos)
    title_patterns = mine_title_patterns(videos)
    saturation_vs_demand = check_saturation_vs_demand(videos)

    ev_cfg = load_settings().get("youtube_recon", {}).get("evidence", {})
    max_v_comments = int(ev_cfg.get("max_videos_for_comments", 3))
    comment_batches: List[Dict[str, Any]] = []
    if not offline_only and recon_client.api_key and videos:
        for v in videos[:max_v_comments]:
            if v.get("video_id"):
                comment_batches.append(recon_client.fetch_video_comments(v["video_id"], offline_only=offline_only))
    comment_questions = mine_repeated_questions(comment_batches)

    competitor_summary = {
        "status": collected.get("status", "INSUFFICIENT_DATA"),
        "reason": collected.get("reason"),
        "sample_size": len(videos),
        "top_videos": [
            {
                "video_id": v.get("video_id"),
                "url": v.get("url"),
                "title": v.get("title"),
                "channel": v.get("channel"),
                "views": v.get("views"),
                "published_at": v.get("published_at"),
                "duration_seconds": v.get("duration_seconds"),
                "channel_median_views": v.get("channel_median_views"),
                "outlier_ratio": v.get("outlier_ratio"),
            }
            for v in videos[:5]
        ],
    }

    return {
        "topic": topic,
        "niche_keyword": query,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "status": collected.get("status", "INSUFFICIENT_DATA"),
        "sample_size": len(videos),
        "competitor_summary": competitor_summary,
        "outliers": outliers,
        "title_patterns": title_patterns,
        "saturation_vs_demand": saturation_vs_demand,
        "comment_questions": comment_questions,
        "policy_heuristic": policy_scan or {"status": "not_run"},
        "cadence_heuristic": cadence or ({"status": "not_run", "note": "No full script provided"} if not script_text else {}),
    }


def scope_evidence_for_ministry(
    evidence_bundle: Dict[str, Any],
    visible_keys: List[str],
) -> Dict[str, Any]:
    """Returns ONLY the evidence keys authorized for a given ministry."""
    return {
        key: evidence_bundle[key]
        for key in visible_keys
        if key in evidence_bundle
    }


def verify_evidence_citation(
    text: str,
    evidence_bundle: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Verifies whether a Young Viewer criticism or vote cites real evidence from the bundle.
    Uncited statements are tagged 'opinion' so they can be weighted lower.
    """
    if not text or not evidence_bundle:
        return {"tag": "opinion", "matched_citations": []}

    matched: List[str] = []
    lower_text = text.lower()

    # Check video URLs, IDs, or exact titles/channels
    for v in evidence_bundle.get("competitor_summary", {}).get("top_videos", []):
        vid = str(v.get("video_id") or "")
        url = str(v.get("url") or "")
        title = str(v.get("title") or "")
        views = v.get("views")
        ratio = v.get("outlier_ratio")
        if url and url.lower() in lower_text:
            matched.append(f"url:{url}")
        elif vid and len(vid) >= 6 and vid in text:
            matched.append(f"video_id:{vid}")
        elif title and len(title) >= 8 and title[:20].lower() in lower_text:
            matched.append(f"title:{title[:30]}")
        if views is not None and f"{int(views):,}".lower() in lower_text or (views is not None and str(views) in text):
            matched.append(f"views:{views}")
        if ratio is not None and str(ratio) in text:
            matched.append(f"outlier_ratio:{ratio}")

    # Check outlier numbers or saturation metrics
    sat = evidence_bundle.get("saturation_vs_demand", {})
    if sat.get("status") == "ok":
        for metric_key in ("median_views", "sample_size", "outlier_count"):
            val = sat.get(metric_key)
            if val is not None and (str(val) in text or (isinstance(val, (int, float)) and f"{int(val):,}" in text)):
                matched.append(f"{metric_key}:{val}")

    # Check repeated question quotes
    for rq in evidence_bundle.get("comment_questions", {}).get("repeated_questions", []):
        q_text = str(rq.get("representative_question") or "")
        if q_text and q_text[:18].lower() in lower_text:
            matched.append(f"comment_question:{q_text[:30]}")

    # Check cadence / policy numbers if measured
    cad = evidence_bundle.get("cadence_heuristic", {})
    if isinstance(cad, dict) and cad.get("danger_zone_count") is not None:
        if "danger" in lower_text and str(cad.get("danger_zone_count")) in text:
            matched.append(f"cadence_danger_zones:{cad.get('danger_zone_count')}")

    # Also treat explicit acknowledgment of insufficient data when sample_size == 0 as grounded ONLY if citing sample_size=0
    if evidence_bundle.get("sample_size", 0) == 0:
        if "insufficient data" in lower_text and ("sample_size=0" in lower_text or "n=0" in lower_text or "0 video" in lower_text):
            matched.append("insufficient_data:sample_size=0")

    unique_matches = list(dict.fromkeys(matched))
    return {
        "tag": "evidence_cited" if unique_matches else "opinion",
        "matched_citations": unique_matches,
    }


def extract_supporting_evidence(evidence_bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extracts concrete supporting evidence links & numbers for final verdict reporting."""
    items: List[Dict[str, Any]] = []
    for v in evidence_bundle.get("competitor_summary", {}).get("top_videos", []):
        items.append({
            "type": "competitor_video",
            "title": v.get("title"),
            "channel": v.get("channel"),
            "url": v.get("url"),
            "views": v.get("views"),
            "channel_median_views": v.get("channel_median_views"),
            "outlier_ratio": v.get("outlier_ratio"),
        })
    sat = evidence_bundle.get("saturation_vs_demand", {})
    if sat.get("status") == "ok":
        items.append({
            "type": "saturation_vs_demand",
            "sample_size": sat.get("sample_size"),
            "median_views": sat.get("median_views"),
            "outlier_count": sat.get("outlier_count"),
            "assessment": sat.get("assessment"),
        })
    if not items:
        items.append({
            "type": "insufficient_data",
            "sample_size": evidence_bundle.get("sample_size", 0),
            "note": "insufficient data (sample_size=0); no live competitor metrics available.",
        })
    return items
