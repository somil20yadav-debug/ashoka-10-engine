"""
Ashoka-10 Engine (A10) - Niche Topic Gap Discovery (`a10 discover`)
Identifies topic gaps with high outlier ratio and low recent saturation,
backed strictly by collected YouTube Data API / DB competitor_videos records.
Never fabricates gaps: returns 'insufficient data' with sample_size when empty.

Query hygiene (v1.3.0): angle modifiers (untold/mystery/collapse/...) are
NOT glued onto the search query by default — that polluted results with
irrelevant Shorts and left the gap list empty. The clean niche is searched;
modifiers are returned separately as angle suggestions and only join the
query when explicitly opted in. Collected videos are then filtered:
Shorts / very short durations are dropped and every title must pass a
relevance check against the niche topic itself.
"""

import re
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.config import load_settings
from core.db import get_connection, init_db
from core.youtube_recon import YouTubeCompetitorRecon

DEFAULT_ANGLE_MODIFIERS = ["untold", "mystery", "collapse", "declassified"]
# YouTube Shorts are <= 60s in the classic definition; a documentary gap
# search wants real long-form competitors, so anything at or under a minute
# (or tagged #shorts) is filtered out. Configurable in settings.yaml.
DEFAULT_MIN_DURATION_SECONDS = 61

_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "at", "to", "for",
    "with", "about", "how", "why", "what", "who", "your", "you", "pov",
}


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def significant_tokens(niche: str, modifiers: Sequence[str] = ()) -> List[str]:
    """Topic tokens that a relevant title should mention.

    Stopwords and angle modifiers are removed: 'ancient shipwrecks mystery'
    is really about ancient shipwrecks, and requiring 'mystery' in the
    title is exactly the pollution this fixes.
    """
    mods = {m.lower() for m in modifiers}
    return [t for t in _tokens(niche)
            if len(t) > 2 and t not in _STOPWORDS and t not in mods]


def build_discover_queries(
    niche: str,
    modifiers: Optional[Sequence[str]] = None,
    include_modifiers: bool = False,
) -> List[str]:
    """Search queries for discover: the clean niche, modifiers separate.

    Modifiers are angle suggestions for the creator, not search terms.
    They only become queries when ``include_modifiers`` is opted into.
    """
    clean = " ".join((niche or "").split())
    queries = [clean] if clean else []
    if include_modifiers:
        for m in modifiers or DEFAULT_ANGLE_MODIFIERS:
            q = f"{clean} {m}".strip()
            if q.lower() not in {x.lower() for x in queries}:
                queries.append(q)
    return queries


def _token_matches(topic_token: str, title_tokens: Sequence[str]) -> bool:
    """Loose match: plural/stem tolerant ('shipwrecks' ~ 'shipwreck'/'wreck')."""
    stem = topic_token[:-1] if topic_token.endswith("s") and len(topic_token) > 3 else topic_token
    for tt in title_tokens:
        tt_stem = tt[:-1] if tt.endswith("s") and len(tt) > 3 else tt
        if tt == topic_token or tt_stem == stem:
            return True
        # Compound containment, e.g. topic 'shipwrecks' vs title 'wreck'.
        if len(tt) >= 4 and (tt in topic_token or topic_token in tt):
            return True
    return False


def relevance_score(title: str, niche: str,
                    modifiers: Sequence[str] = DEFAULT_ANGLE_MODIFIERS) -> float:
    """Fraction of significant niche tokens present in the title (0..1)."""
    topic_tokens = significant_tokens(niche, modifiers)
    if not topic_tokens:
        return 1.0
    title_tokens = _tokens(title)
    hits = sum(1 for t in topic_tokens if _token_matches(t, title_tokens))
    return round(hits / len(topic_tokens), 3)


def is_short(video: Dict[str, Any],
             min_duration_seconds: int = DEFAULT_MIN_DURATION_SECONDS) -> bool:
    """True for Shorts / sub-threshold durations / #shorts-tagged titles."""
    title = (video.get("title") or "").lower()
    if "#shorts" in title or "#short" in title:
        return True
    duration = video.get("duration_seconds")
    if duration is None:
        return False  # unknown duration: keep, relevance still applies
    try:
        return float(duration) < float(min_duration_seconds)
    except (TypeError, ValueError):
        return False


def filter_videos(
    videos: List[Dict[str, Any]],
    niche: str,
    modifiers: Sequence[str] = DEFAULT_ANGLE_MODIFIERS,
    min_duration_seconds: int = DEFAULT_MIN_DURATION_SECONDS,
    min_relevance: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Drop Shorts and off-topic videos; report what was dropped and why.

    ``min_relevance=None`` means at least one significant niche token must
    appear in the title. Each kept video gains a ``relevance_score``.
    """
    topic_tokens = significant_tokens(niche, modifiers)
    threshold = min_relevance
    if threshold is None:
        threshold = (1.0 / len(topic_tokens)) if topic_tokens else 0.0
    kept: List[Dict[str, Any]] = []
    dropped = {"shorts_or_too_short": 0, "irrelevant": 0}
    for v in videos:
        if is_short(v, min_duration_seconds):
            dropped["shorts_or_too_short"] += 1
            continue
        score = relevance_score(v.get("title") or "", niche, modifiers)
        if score < threshold:
            dropped["irrelevant"] += 1
            continue
        kept.append({**v, "relevance_score": score})
    return kept, dropped


def _clean_cluster_key(keyword: str, niche: str,
                       modifiers: Sequence[str]) -> str:
    """Cluster by the real topic, not by the polluted query that found it.

    Legacy rows collected under 'ancient shipwrecks mystery' cluster with
    rows collected under the clean 'ancient shipwrecks' query.
    """
    mods = {m.lower() for m in modifiers}
    words = [w for w in (keyword or "").split() if w.lower() not in mods]
    return " ".join(words).strip() or niche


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

    niche_tokens = significant_tokens(niche, DEFAULT_ANGLE_MODIFIERS)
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
    include_angle_modifiers: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Finds high-outlier, low-saturation topic gaps within a niche.
    Each returned gap cites real video URLs, views, channel median views, and outlier_ratio.

    The search query is the clean niche; angle modifiers stay separate
    (returned as ``angle_suggestions``) unless ``include_angle_modifiers``
    or the ``discover.use_angle_modifiers_in_queries`` setting opts in.
    Shorts and off-topic titles are filtered before gap maths, and the
    drop counts are reported instead of silently shrinking the sample.
    """
    settings = load_settings()
    disc_cfg = settings.get("discover", {})
    min_outlier_ratio = float(disc_cfg.get("min_outlier_ratio", 2.0))
    max_recent_ratio = float(disc_cfg.get("max_recent_90d_ratio", 0.6))
    max_median_views = int(disc_cfg.get("max_median_views_for_low_saturation", 500000))
    gap_limit = int(max_gaps if max_gaps is not None else disc_cfg.get("max_gaps", 10))
    modifiers = list(disc_cfg.get("angle_modifiers", DEFAULT_ANGLE_MODIFIERS))
    if include_angle_modifiers is None:
        include_angle_modifiers = bool(disc_cfg.get("use_angle_modifiers_in_queries", False))
    min_duration = int(disc_cfg.get("min_duration_seconds", DEFAULT_MIN_DURATION_SECONDS))
    min_relevance = disc_cfg.get("min_relevance_score")
    min_relevance = float(min_relevance) if min_relevance is not None else None
    # Fetch wider than the old default of 5: filtering Shorts/irrelevant
    # hits must not leave an empty sample behind.
    fetch_per_query = int(disc_cfg.get("fetch_per_query", 15))

    queries = build_discover_queries(niche, modifiers, include_angle_modifiers)

    recon_client = recon or YouTubeCompetitorRecon()
    all_videos_by_id: Dict[str, Dict[str, Any]] = {}

    if not offline_only and getattr(recon_client, 'has_credentials', recon_client.api_key):
        for q in queries:
            res = recon_client.collect_competitor_videos(
                q, max_results=fetch_per_query, offline_only=False, save_to_db=True)
            for v in res.get("videos", []):
                if v.get("video_id"):
                    all_videos_by_id[v["video_id"]] = v
    else:
        for v in _load_db_videos_for_niche(niche, queries):
            if v.get("video_id"):
                all_videos_by_id[v["video_id"]] = v

    raw_videos = list(all_videos_by_id.values())
    videos, dropped = filter_videos(
        raw_videos, niche, modifiers,
        min_duration_seconds=min_duration, min_relevance=min_relevance)
    diagnostics = {
        "queries_used": queries,
        "angle_suggestions": modifiers,
        "angle_modifiers_in_queries": bool(include_angle_modifiers),
        "raw_sample_size": len(raw_videos),
        "filtered_out": dropped,
        "min_duration_seconds": min_duration,
    }
    if not videos:
        return {
            "status": "insufficient data",
            "niche": niche,
            "sample_size": 0,
            "reason": "offline_or_no_collected_competitor_videos"
                      if not raw_videos else "all_collected_videos_filtered_out",
            "topic_gaps": [],
            **diagnostics,
        }

    # Group collected videos by their (cleaned) topic cluster
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for v in videos:
        key = _clean_cluster_key(v.get("niche_keyword") or niche, niche, modifiers)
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
            "angle_suggestions": modifiers,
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
                    "duration_seconds": v.get("duration_seconds"),
                    "relevance_score": v.get("relevance_score"),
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
            "min_duration_seconds": min_duration,
        },
        "topic_gaps": topic_gaps,
        **diagnostics,
    }
