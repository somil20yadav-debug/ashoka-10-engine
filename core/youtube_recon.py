"""
The Ashoka-10 Engine (A10) - Real-Time YouTube Competitor Recon
Queries YouTube Data API v3 directly via REST requests to pull real-time
competitor view counts, saturation scores, and title formulas.
"""

import os
import requests
from pathlib import Path
from dotenv import load_dotenv
from typing import Dict, List, Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

class YouTubeCompetitorRecon:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("YOUTUBE_API_KEY")

    def analyze_topic_saturation(self, topic: str, max_results: int = 5) -> Dict[str, Any]:
        """
        Direct REST query to YouTube Data API v3 to pull real competitor videos & views.
        """
        if not self.api_key:
            return self._simulated_recon(topic)

        try:
            # 1. Search for relevant videos
            search_url = "https://www.googleapis.com/youtube/v3/search"
            params = {
                "part": "snippet",
                "q": topic,
                "type": "video",
                "maxResults": max_results,
                "order": "relevance",
                "key": self.api_key
            }
            resp = requests.get(search_url, params=params, timeout=15)
            if resp.status_code != 200:
                print(f"[A10 YOUTUBE API ERROR] HTTP {resp.status_code}: {resp.text[:100]}")
                return self._simulated_recon(topic)

            search_data = resp.json()
            items = search_data.get("items", [])
            video_ids = [item["id"]["videoId"] for item in items if "id" in item and "videoId" in item["id"]]

            if not video_ids:
                return {"status": "LIVE_API_EMPTY", "saturation_level": "LOW", "competitor_count": 0, "average_views": 0, "top_competitors": []}

            # 2. Fetch view count statistics
            stats_url = "https://www.googleapis.com/youtube/v3/videos"
            stats_params = {
                "part": "statistics,snippet",
                "id": ",".join(video_ids),
                "key": self.api_key
            }
            stats_resp = requests.get(stats_url, params=stats_params, timeout=15)
            competitors = []
            total_views = 0

            if stats_resp.status_code == 200:
                for v in stats_resp.json().get("items", []):
                    views = int(v["statistics"].get("viewCount", 0))
                    total_views += views
                    competitors.append({
                        "title": v["snippet"]["title"],
                        "channel": v["snippet"]["channelTitle"],
                        "views": views,
                        "published_at": v["snippet"]["publishedAt"][:10]
                    })

            avg_views = total_views // max(len(competitors), 1)
            saturation = "HIGH" if avg_views > 500000 else ("MEDIUM" if avg_views > 80000 else "LOW")

            return {
                "status": "LIVE_YOUTUBE_API_VERIFIED",
                "topic": topic,
                "competitor_count": len(competitors),
                "average_views": avg_views,
                "saturation_level": saturation,
                "top_competitors": competitors,
                "recommendation": "INVERT_ANGLE_MANDATORY" if saturation == "HIGH" else "STANDARD_OR_INVERTED"
            }

        except Exception as e:
            print(f"[A10 YOUTUBE EXCEPTION] {e}")
            return self._simulated_recon(topic)

    def _simulated_recon(self, topic: str) -> Dict[str, Any]:
        """Fallback in case of internet timeout."""
        return {
            "status": "OFFLINE_FALLBACK",
            "topic": topic,
            "competitor_count": 3,
            "average_views": 75000,
            "saturation_level": "MEDIUM",
            "top_competitors": [],
            "recommendation": "INVERT_ANGLE_MANDATORY"
        }
