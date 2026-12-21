"""
The Ashoka-10 Engine (A10) - YouTube Data API v3 Competitor Recon & Collector
Queries YouTube Data API v3 with retries, timeouts, and disk caching.
Collects competitor videos, durations, channel median views, outlier ratios, and comments
into SQLite (`competitor_videos`). Never fabricates metrics when unavailable.
"""

import json
import os
import pathlib
import random
import shlex
import subprocess
import sys
import re
import statistics
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import requests
from dotenv import load_dotenv

from core.cache import ResponseCache
from core.config import PROJECT_ROOT, get_default_user_id, get_default_workspace_id, load_settings
from core.db import get_connection, init_db

load_dotenv(PROJECT_ROOT / ".env")

# Optional secure-helper bridge: when no YOUTUBE_API_KEY is in .env, A10 can
# fetch through an external helper command that holds the key elsewhere
# (for example Muse secure storage). The helper contract is:
#   <cmd> <endpoint> --param KEY=VALUE ...   ->  YouTube API JSON on stdout
# Configure with A10_YOUTUBE_HELPER_CMD; the default below is used only when
# that file actually exists, so a standalone clone behaves exactly as before.
DEFAULT_YOUTUBE_HELPER = (
    pathlib.Path.home() / "workspace" / "custom-connectors"
    / "custom.youtube-data-api" / "bin" / "youtube.py"
)


def youtube_helper_cmd():
    """Helper command as an argv list, or None when no bridge is available."""
    configured = (os.getenv("A10_YOUTUBE_HELPER_CMD") or "").strip()
    if configured.lower() in ("none", "off", "disabled"):
        return None  # explicit opt-out, e.g. offline tests
    if configured:
        return shlex.split(configured)
    if DEFAULT_YOUTUBE_HELPER.exists():
        return [sys.executable, str(DEFAULT_YOUTUBE_HELPER)]
    return None


def parse_iso8601_duration(duration_iso: str) -> Optional[int]:
    """Converts ISO-8601 YouTube duration (e.g., PT12M34S) to total seconds."""
    if not duration_iso:
        return None
    match = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", duration_iso.strip())
    if not match:
        return None
    days, hours, minutes, seconds = (int(g or 0) for g in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


class YouTubeCompetitorRecon:
    def __init__(
        self,
        api_key: Optional[str] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
        cache: Optional[ResponseCache] = None,
    ):
        load_dotenv(PROJECT_ROOT / ".env")
        raw_key = api_key if api_key is not None else os.getenv("YOUTUBE_API_KEY")
        if raw_key and raw_key.strip().startswith("your_") and raw_key.strip().endswith("_here"):
            raw_key = None
        self.api_key = raw_key.strip() if raw_key else None

        cfg = load_settings().get("youtube_recon", {})
        self.default_max_results = int(cfg.get("max_results", 5))
        self.timeout_seconds = float(cfg.get("timeout_seconds", 15))
        self.max_retries = int(cfg.get("max_retries", 2))
        self.backoff_base = float(cfg.get("backoff_base_seconds", 1.0))
        self.cache_enabled = bool(cfg.get("cache_enabled", True))
        self.cache = cache or ResponseCache(
            namespace="youtube_recon",
            ttl_seconds=int(cfg.get("cache_ttl_seconds", 3600)),
        )
        sat = cfg.get("saturation_thresholds", {})
        self.high_avg_views = int(sat.get("high_avg_views", 500000))
        self.medium_avg_views = int(sat.get("medium_avg_views", 80000))

        ev_cfg = cfg.get("evidence", {})
        self.max_channel_videos_for_median = int(ev_cfg.get("max_channel_videos_for_median", 10))
        self.min_channel_videos_for_median = int(ev_cfg.get("min_channel_videos_for_median", 3))
        self.max_comments_per_video = int(ev_cfg.get("max_comments_per_video", 50))
        self._sleep = sleep_fn or time.sleep

    @property
    def has_credentials(self) -> bool:
        """True when live data is reachable: env key OR secure helper bridge."""
        return bool(self.api_key) or youtube_helper_cmd() is not None

    @property
    def credential_source(self) -> str:
        if self.api_key:
            return "env:YOUTUBE_API_KEY"
        if youtube_helper_cmd() is not None:
            return "helper:A10_YOUTUBE_HELPER_CMD"
        return "none"

    def _get_json_via_helper(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Fetch through the external helper; the key never enters A10."""
        cmd = youtube_helper_cmd()
        if cmd is None:
            raise RuntimeError("missing_youtube_api_key")
        endpoint = url.rstrip("/").rsplit("/", 1)[-1]
        argv = list(cmd) + [endpoint]
        for key, value in params.items():
            if key == "key":
                continue  # the helper adds its own credential securely
            argv += ["--param", f"{key}={value}"]
        try:
            proc = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=max(150.0, self.timeout_seconds))  # helper may wait on an approval tap
        except subprocess.TimeoutExpired:
            raise RuntimeError("helper_timeout: YouTube helper did not answer in time")
        if proc.returncode != 0:
            detail = (proc.stdout or proc.stderr or "").strip()[:200]
            raise RuntimeError(f"helper_error: exit {proc.returncode}: {detail}")
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError:
            raise RuntimeError("helper_error: helper did not return JSON")

    def _get_json_with_retry(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not self.api_key:
            return self._get_json_via_helper(url, params)
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.get(url, params=params, timeout=self.timeout_seconds)
                if resp.status_code == 200:
                    return resp.json()
                preview = (resp.text or "")[:200]
                if resp.status_code in (401, 403):
                    is_quota = "quota" in preview.lower() or "ratelimit" in preview.lower()
                    tag = "quota_exceeded" if is_quota else "auth_or_disabled"
                    raise RuntimeError(f"{tag}: HTTP {resp.status_code}: {preview}")
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_err = RuntimeError(f"http_{resp.status_code}: {preview}")
                    if attempt < self.max_retries:
                        self._sleep(self.backoff_base * (2 ** attempt) + random.uniform(0.0, 0.2))
                        continue
                    raise last_err
                raise RuntimeError(f"http_{resp.status_code}: {preview}")
            except requests.RequestException as exc:
                last_err = RuntimeError(f"network_error: {exc}")
                if attempt < self.max_retries:
                    self._sleep(self.backoff_base * (2 ** attempt) + random.uniform(0.0, 0.2))
                    continue
                raise last_err
        raise last_err or RuntimeError("unknown_error")

    def fetch_channel_median_views(
        self,
        channel_id: str,
        offline_only: bool = False,
    ) -> Optional[float]:
        """
        Fetches recent uploads for a channel via YouTube Data API and returns median view count.
        Returns None if offline, missing key, or fewer than min_channel_videos_for_median are found.
        """
        if offline_only or not self.has_credentials or not channel_id:
            return None

        cache_key = self.cache.make_key({"op": "channel_median", "channel_id": channel_id})
        if self.cache_enabled:
            cached = self.cache.get(cache_key)
            if isinstance(cached, dict) and "median_views" in cached:
                return cached["median_views"]

        try:
            ch_data = self._get_json_with_retry(
                "https://www.googleapis.com/youtube/v3/channels",
                {"part": "contentDetails", "id": channel_id, "key": self.api_key},
            )
            ch_items = ch_data.get("items", [])
            if not ch_items:
                return None
            uploads_playlist = (
                ch_items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            )
            if not uploads_playlist:
                return None

            pl_data = self._get_json_with_retry(
                "https://www.googleapis.com/youtube/v3/playlistItems",
                {
                    "part": "contentDetails",
                    "playlistId": uploads_playlist,
                    "maxResults": self.max_channel_videos_for_median,
                    "key": self.api_key,
                },
            )
            vids = [
                it.get("contentDetails", {}).get("videoId")
                for it in pl_data.get("items", [])
                if it.get("contentDetails", {}).get("videoId")
            ]
            if len(vids) < self.min_channel_videos_for_median:
                return None

            stats_data = self._get_json_with_retry(
                "https://www.googleapis.com/youtube/v3/videos",
                {"part": "statistics", "id": ",".join(vids), "key": self.api_key},
            )
            view_counts = [
                int(v.get("statistics", {}).get("viewCount", 0))
                for v in stats_data.get("items", [])
                if v.get("statistics", {}).get("viewCount") is not None
            ]
            if len(view_counts) < self.min_channel_videos_for_median:
                return None

            median_val = float(statistics.median(view_counts))
            if self.cache_enabled:
                self.cache.set(cache_key, {"median_views": median_val, "sample_size": len(view_counts)})
            return median_val
        except Exception:
            return None

    def collect_competitor_videos(
        self,
        niche_keyword: str,
        max_results: Optional[int] = None,
        offline_only: bool = False,
        save_to_db: bool = True,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """
        Collects competitor videos from YouTube Data API v3, computes channel_median_views
        and outlier_ratio = views / channel_median_views, and stores them in competitor_videos.
        Falls back to existing DB rows for the same niche_keyword if offline; never fabricates data.
        """
        limit = max_results or self.default_max_results
        if offline_only or not self.has_credentials:
            db_rows = self.get_cached_db_videos(niche_keyword, limit=limit)
            if db_rows:
                return {
                    "status": "DB_CACHED_EVIDENCE",
                    "reason": "offline_or_missing_key_using_saved_db_rows",
                    "niche_keyword": niche_keyword,
                    "sample_size": len(db_rows),
                    "videos": db_rows,
                }
            return {
                "status": "INSUFFICIENT_DATA",
                "reason": "offline_mode" if offline_only else "missing_youtube_api_key",
                "niche_keyword": niche_keyword,
                "sample_size": 0,
                "videos": [],
            }

        cache_key = self.cache.make_key({"op": "collect_videos", "q": niche_keyword, "limit": limit})
        if self.cache_enabled and not force_refresh:
            cached = self.cache.get(cache_key)
            if isinstance(cached, dict) and cached.get("status") == "LIVE_YOUTUBE_API_VERIFIED":
                if save_to_db and cached.get("videos"):
                    self._save_videos_to_db(cached["videos"])
                out = dict(cached)
                out["cached"] = True
                return out

        try:
            search_data = self._get_json_with_retry(
                "https://www.googleapis.com/youtube/v3/search",
                {
                    "part": "snippet",
                    "q": niche_keyword,
                    "type": "video",
                    "maxResults": limit,
                    "order": "relevance",
                    "key": self.api_key,
                },
            )
            video_ids = [
                item["id"]["videoId"]
                for item in search_data.get("items", [])
                if isinstance(item.get("id"), dict) and item["id"].get("videoId")
            ]
            if not video_ids:
                return {
                    "status": "INSUFFICIENT_DATA",
                    "reason": "live_api_empty",
                    "niche_keyword": niche_keyword,
                    "sample_size": 0,
                    "videos": [],
                }

            stats_data = self._get_json_with_retry(
                "https://www.googleapis.com/youtube/v3/videos",
                {
                    "part": "statistics,snippet,contentDetails",
                    "id": ",".join(video_ids),
                    "key": self.api_key,
                },
            )

            now_iso = datetime.now(timezone.utc).isoformat()
            channel_medians: Dict[str, Optional[float]] = {}
            videos: List[Dict[str, Any]] = []

            for v in stats_data.get("items", []):
                vid = v.get("id", "")
                snippet = v.get("snippet", {})
                stats = v.get("statistics", {})
                details = v.get("contentDetails", {})

                channel_id = snippet.get("channelId", "")
                if channel_id and channel_id not in channel_medians:
                    channel_medians[channel_id] = self.fetch_channel_median_views(channel_id)
                median_views = channel_medians.get(channel_id)

                views = int(stats.get("viewCount", 0))
                outlier_ratio = (
                    round(views / median_views, 2)
                    if (median_views is not None and median_views > 0)
                    else None
                )
                duration_iso = details.get("duration", "")
                duration_sec = parse_iso8601_duration(duration_iso)

                videos.append({
                    "video_id": vid,
                    "niche_keyword": niche_keyword,
                    "title": snippet.get("title", ""),
                    "channel_id": channel_id,
                    "channel": snippet.get("channelTitle", ""),
                    "views": views,
                    "published_at": (snippet.get("publishedAt") or "")[:10],
                    "duration": duration_iso,
                    "duration_seconds": duration_sec,
                    "channel_median_views": median_views,
                    "outlier_ratio": outlier_ratio,
                    "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
                    "collected_at": now_iso,
                    "workspace_id": get_default_workspace_id(),
                    "user_id": get_default_user_id(),
                })

            if save_to_db and videos:
                self._save_videos_to_db(videos)

            result = {
                "status": "LIVE_YOUTUBE_API_VERIFIED" if videos else "INSUFFICIENT_DATA",
                "niche_keyword": niche_keyword,
                "sample_size": len(videos),
                "videos": videos,
                "cached": False,
            }
            if self.cache_enabled and videos:
                self.cache.set(cache_key, result)
            return result

        except Exception as exc:
            return {
                "status": "INSUFFICIENT_DATA",
                "reason": str(exc),
                "niche_keyword": niche_keyword,
                "sample_size": 0,
                "videos": [],
            }

    def _save_videos_to_db(self, videos: List[Dict[str, Any]]) -> None:
        init_db()
        with get_connection() as conn:
            conn.executemany(
                """
                INSERT INTO competitor_videos (
                    video_id, niche_keyword, title, channel_id, channel, views,
                    published_at, duration, duration_seconds, channel_median_views,
                    outlier_ratio, url, collected_at, workspace_id, user_id
                )
                VALUES (
                    :video_id, :niche_keyword, :title, :channel_id, :channel, :views,
                    :published_at, :duration, :duration_seconds, :channel_median_views,
                    :outlier_ratio, :url, :collected_at, :workspace_id, :user_id
                )
                ON CONFLICT(video_id) DO UPDATE SET
                    niche_keyword=excluded.niche_keyword,
                    title=excluded.title,
                    views=excluded.views,
                    channel_median_views=COALESCE(excluded.channel_median_views, competitor_videos.channel_median_views),
                    outlier_ratio=COALESCE(excluded.outlier_ratio, competitor_videos.outlier_ratio),
                    collected_at=excluded.collected_at
                """,
                videos,
            )
            conn.commit()

    def get_cached_db_videos(self, niche_keyword: str, limit: int = 20) -> List[Dict[str, Any]]:
        init_db()
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT video_id, niche_keyword, title, channel_id, channel, views,
                       published_at, duration, duration_seconds, channel_median_views,
                       outlier_ratio, url, collected_at
                FROM competitor_videos
                WHERE lower(niche_keyword) = lower(?)
                ORDER BY views DESC
                LIMIT ?
                """,
                (niche_keyword, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def fetch_video_comments(
        self,
        video_id: str,
        max_comments: Optional[int] = None,
        offline_only: bool = False,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """Fetches top-level comments for a video to mine repeated audience questions."""
        if offline_only or not self.has_credentials or not video_id:
            return {
                "status": "INSUFFICIENT_DATA",
                "reason": "offline_or_missing_key",
                "video_id": video_id,
                "sample_size": 0,
                "comments": [],
            }

        limit = max_comments or self.max_comments_per_video
        cache_key = self.cache.make_key({"op": "comments", "video_id": video_id, "limit": limit})
        if self.cache_enabled and not force_refresh:
            cached = self.cache.get(cache_key)
            if isinstance(cached, dict) and cached.get("status") == "LIVE_YOUTUBE_API_VERIFIED":
                return cached

        try:
            data = self._get_json_with_retry(
                "https://www.googleapis.com/youtube/v3/commentThreads",
                {
                    "part": "snippet",
                    "videoId": video_id,
                    "maxResults": min(limit, 100),
                    "order": "relevance",
                    "textFormat": "plainText",
                    "key": self.api_key,
                },
            )
            comments: List[Dict[str, Any]] = []
            for item in data.get("items", []):
                top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                text = (top.get("textDisplay") or "").strip()
                if text:
                    comments.append({
                        "text": text,
                        "like_count": int(top.get("likeCount", 0)),
                    })

            result = {
                "status": "LIVE_YOUTUBE_API_VERIFIED",
                "video_id": video_id,
                "sample_size": len(comments),
                "comments": comments,
            }
            if self.cache_enabled:
                self.cache.set(cache_key, result)
            return result
        except Exception as exc:
            return {
                "status": "INSUFFICIENT_DATA",
                "reason": str(exc),
                "video_id": video_id,
                "sample_size": 0,
                "comments": [],
            }

    def analyze_topic_saturation(
        self,
        topic: str,
        max_results: Optional[int] = None,
        offline_only: bool = False,
    ) -> Dict[str, Any]:
        """
        Backward-compatible saturation check backed by collect_competitor_videos.
        Returns INSUFFICIENT_DATA with sample_size=0 when offline or missing credentials.
        """
        collected = self.collect_competitor_videos(
            topic, max_results=max_results, offline_only=offline_only, save_to_db=True
        )
        videos = collected.get("videos", [])
        if not videos:
            return self._insufficient_data(topic, reason=collected.get("reason", "no_videos"))

        avg_views = sum(int(v.get("views", 0)) for v in videos) // len(videos)
        if avg_views > self.high_avg_views:
            saturation = "HIGH"
        elif avg_views > self.medium_avg_views:
            saturation = "MEDIUM"
        else:
            saturation = "LOW"

        return {
            "status": collected["status"],
            "topic": topic,
            "sample_size": len(videos),
            "competitor_count": len(videos),
            "average_views": avg_views,
            "saturation_level": saturation,
            "top_competitors": videos,
            "recommendation": "INVERT_ANGLE_MANDATORY" if saturation == "HIGH" else "STANDARD_OR_INVERTED",
            "cached": bool(collected.get("cached", False)),
        }

    def _insufficient_data(self, topic: str, reason: str) -> Dict[str, Any]:
        """Honest fallback when no live YouTube data is available (never fabricates metrics)."""
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": reason,
            "topic": topic,
            "sample_size": 0,
            "competitor_count": 0,
            "average_views": None,
            "saturation_level": "insufficient data",
            "top_competitors": [],
            "recommendation": "INSUFFICIENT_DATA_MANUAL_REVIEW",
            "cached": False,
        }
