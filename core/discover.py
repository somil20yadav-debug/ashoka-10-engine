"""
Ashoka-10 Engine (A10) - Niche Topic Gap Discovery (`a10 discover`)
Identifies topic gaps with high outlier ratio and low recent saturation,
backed strictly by collected YouTube Data API / DB competitor_videos records.
Never fabricates gaps: returns 'insufficient data' with sample_size when empty.
"""

import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.config import load_channels, load_settings
from core.db import get_connection, init_db
from core.youtube_recon import YouTubeCompetitorRecon


def _load_db_videos_for_niche(niche: str, queries: List[str]) -> List[Dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT video_id, niche_keyword, title, channel_id, channel, views,
                   published_at, duration, duration_seconds, channel_median_views,
                   outlier_ratio, url, collected_at
            FROM competitor_videos
            ORDER BY views DESC
            """
        ).fetchall()

    niche_tokens = [t.lower() for t in niche.split() if len(t) > 2]
    query_lows = {q.lower() for q in queries}
    matched: List[Dict[str, Any]] = []
    for row in rows:
        d = dict(row)
        nk = (d.get("niche_keyword") or "").lower()
        title_low = (d.get("title") or "").lower()
        if nk in query_lows or (niche_tokens and all(tok in nk or tok in title_low for tok in niche_tokens)):
            matched.append(d)
    return matched


def discover_topic_gaps(
    niche: str,
    offline_only: bool = False,
    recon: Optional[YouTubeCompetitorRecon] = None,
    max_gaps: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Finds high-outlier, low-saturation topic gaps within a niche.
    Each returned gap cites real video URLs, views, channel median views, and outlier_ratio.
    """
    settings = load_settings()
    disc_cfg = settings.get("discover", {})
    min_outlier_ratio = float(disc_cfg.get("min_outlier_ratio", 2.0))
    max_recent_ratio = float(disc_cfg.get("max_recent_90d_ratio", 0.6))
    max_median_views = int(disc_cfg.get("max_median_views_for_low_saturation", 500000))
    gap_limit = int(max_gaps if max_gaps is not None else disc_cfg.get("max_gaps", 10))
    modifiers = list(disc_cfg.get("angle_modifiers", ["untold", "mystery", "collapse", "declassified"]))

    channels_cfg = load_channels()
    seed_topics = [t for t in channels_cfg.get("seed_topics", []) if t]

    queries = [niche] + [f"{niche} {m}" for m in modifiers]
    for st in seed_topics:
        if st.lower() not in {q.lower() for q in queries}:
            queries.append(st)

    recon_client = recon or YouTubeCompetitorRecon()
    all_videos_by_id: Dict[str, Dict[str, Any]] = {}

    if not offline_only and getattr(recon_client, 'has_credentials', recon_client.api_key):
        for q in queries[: 1 + len(modifiers)]:
            res = recon_client.collect_competitor_videos(q, offline_only=False, save_to_db=True)
            for v in res.get("videos", []):
                if v.get("video_id"):
                    all_videos_by_id[v["video_id"]] = v
    else:
        for v in _load_db_videos_for_niche(niche, queries):
            if v.get("video_id"):
                all_videos_by_id[v["video_id"]] = v

    videos = list(all_videos_by_id.values())
    if not videos:
        return {
            "status": "insufficient data",
            "niche": niche,
            "sample_size": 0,
            "reason": "offline_or_no_collected_competitor_videos",
            "topic_gaps": [],
        }

    # Group collected videos by their niche_keyword cluster
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for v in videos:
        key = (v.get("niche_keyword") or niche).strip()
        grouped.setdefault(key, []).append(v)

    cutoff_90d = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
    topic_gaps: List[Dict[str, Any]] = []

    for cluster_topic, items in grouped.items():
        with_ratios = [v for v in items if v.get("outlier_ratio") is not None]
        if not with_ratios:
            continue
        outliers = sorted(
            [v for v in with_ratios if float(v["outlier_ratio"]) >= min_outlier_ratio],
            key=lambda x: float(x["outlier_ratio"]),
            reverse=True,
        )
        if not outliers:
            continue

        views_list = [int(v.get("views", 0)) for v in items]
        median_views = float(statistics.median(views_list))
        recent_90d = sum(1 for v in items if (v.get("published_at") or "") >= cutoff_90d)
        recent_ratio = round(recent_90d / len(items), 2)

        low_saturation = (recent_ratio <= max_recent_ratio) and (median_views <= max_median_views)
        if not low_saturation:
            continue

        top_outlier = outliers[0]
        topic_gaps.append({
            "topic_cluster": cluster_topic,
            "sample_size": len(items),
            "outlier_count": len(outliers),
            "max_outlier_ratio": float(top_outlier["outlier_ratio"]),
            "cluster_median_views": median_views,
            "recent_90d_ratio": recent_ratio,
            "saturation_signal": "LOW_SATURATION_HIGH_OUTLIER",
            "evidence": [
                {
                    "video_id": v.get("video_id"),
                    "url": v.get("url"),
                    "title": v.get("title"),
                    "channel": v.get("channel"),
                    "views": v.get("views"),
                    "channel_median_views": v.get("channel_median_views"),
                    "outlier_ratio": v.get("outlier_ratio"),
                    "published_at": v.get("published_at"),
                }
                for v in outliers[:3]
            ],
        })

    topic_gaps.sort(key=lambda g: (g["max_outlier_ratio"], g["outlier_count"]), reverse=True)
    topic_gaps = topic_gaps[:gap_limit]

    return {
        "status": "ok" if topic_gaps else "no_qualifying_gaps",
        "niche": niche,
        "sample_size": len(videos),
        "thresholds": {
            "min_outlier_ratio": min_outlier_ratio,
            "max_recent_90d_ratio": max_recent_ratio,
            "max_median_views_for_low_saturation": max_median_views,
        },
        "topic_gaps": topic_gaps,
    }
