"""Outcome learning: what actually worked on the channel, fed back to the writer.

Long and Shorts are kept apart (``video_format`` + ``duration_seconds`` on
``my_videos``) because a hook that wins a 45-second Short is not evidence
for a 12-minute video. ``lessons(fmt)`` compares the top and bottom third
by views and reports the title/hook shapes that separate them; the writer
applies those shapes and refuses to quietly repeat a dead topic.

Honesty rule: views are public data. Retention and CTR are not (YouTube
Studio only), so nothing here claims them; a lesson says "titles shaped
like X got more views", never "X retained better", unless real Studio
numbers were recorded on the row.
"""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from core.db import get_connection, init_db

# Title/hook shapes worth separating winners from losers on.
SHAPES = {
    "question": r"\?",
    "why_how": r"\b(why|how)\b",
    "never_no": r"\b(never|no one|nobody|nothing|not)\b",
    "number": r"\d",
    "series_part": r"\b(part|finale|episode)\b",
    "secret_mystery": r"\b(secret|mystery|hidden|alive|truth|vanished|disappeared)\b",
    "pov": r"\bpov\b",
    "you_your": r"\b(you|your)\b",
}
_STOP = set("the a an and or of to in on for with is are was were it its "
            "this that part finale documentary history animation".split())


def format_of(duration_seconds: Optional[float]) -> Optional[str]:
    if not duration_seconds:
        return None
    return "shorts" if duration_seconds <= 180 else "long"


def import_outcomes_json(paths: Sequence[str]) -> Dict[str, Any]:
    """Import channel video JSON (id/title/date/views/likes/comments/secs).

    Idempotent: re-importing updates views instead of duplicating rows, so
    refreshing the same export is how new results join the loop.
    """
    init_db()
    imported = 0
    with get_connection() as conn:
        for path in paths:
            rows = json.loads(Path(path).read_text(encoding="utf-8"))
            for v in rows:
                secs = v.get("secs") or v.get("duration_seconds")
                conn.execute(
                    "INSERT INTO my_videos (video_id, title, published_at, views,"
                    " impressions, video_format, duration_seconds, source_csv,"
                    " imported_at) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)"
                    " ON CONFLICT(video_id) DO UPDATE SET views=excluded.views,"
                    " title=excluded.title, video_format=excluded.video_format,"
                    " duration_seconds=excluded.duration_seconds",
                    (v.get("id") or v.get("video_id"), v["title"],
                     v.get("date") or v.get("published_at"),
                     int(v.get("views") or 0), format_of(secs), secs,
                     f"json:{Path(path).name}",
                     datetime.now(timezone.utc).isoformat()))
                imported += 1
        conn.commit()
        counts = dict(conn.execute(
            "SELECT video_format, COUNT(*) FROM my_videos"
            " WHERE video_format IS NOT NULL GROUP BY video_format").fetchall())
    return {"status": "IMPORTED", "rows": imported, "by_format": counts}


def _terms(titles: Sequence[str]) -> Counter:
    out: Counter = Counter()
    for t in titles:
        out.update(w for w in re.findall(r"[a-z]{3,}", t.lower())
                   if w not in _STOP)
    return out


def lessons(fmt: str = "long") -> Dict[str, Any]:
    """Winner-vs-loser lesson for one format. Empty sample says so."""
    fmt = "shorts" if str(fmt).lower().startswith("short") else "long"
    init_db()
    with get_connection() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT title, views, duration_seconds FROM my_videos"
            " WHERE video_format=? ORDER BY views DESC", (fmt,))]
    if len(rows) < 6:
        return {"format": fmt, "sample": len(rows), "ready": False,
                "note": "Not enough recorded outcomes yet (need 6+ per format); "
                        "record results with `a10 record-result` or "
                        "`a10 import-outcomes`."}
    third = max(1, len(rows) // 3)
    winners, losers = rows[:third], rows[-third:]
    def shape_rate(group):
        return {name: round(sum(bool(re.search(p, r["title"], re.I))
                                 for r in group) / len(group), 2)
                for name, p in SHAPES.items()}
    win_shapes, lose_shapes = shape_rate(winners), shape_rate(losers)
    winning = [s for s in SHAPES if win_shapes[s] - lose_shapes[s] >= 0.25]
    losing = [s for s in SHAPES if lose_shapes[s] - win_shapes[s] >= 0.25]
    win_terms = [t for t, _ in _terms([r["title"] for r in winners]).most_common(8)]
    lose_terms = [t for t, _ in _terms([r["title"] for r in losers]).most_common(8)
                  if t not in win_terms]
    guidance = []
    if winning:
        guidance.append("Winning title/hook shapes here: " + ", ".join(winning)
                        + " - open with that shape.")
    if losing:
        guidance.append("Shapes that died here: " + ", ".join(losing)
                        + " - do not open with those.")
    if win_terms:
        guidance.append("Terms in winning titles: " + ", ".join(win_terms[:5]) + ".")
    guidance.append("Dead topics (bottom third) must not be repeated as-is: "
                    + "; ".join(r["title"][:60] for r in losers[:3]) + ".")
    return {
        "format": fmt, "sample": len(rows), "ready": True,
        "avg_views": round(sum(r["views"] for r in rows) / len(rows), 1),
        "winners": [{"title": r["title"], "views": r["views"]} for r in winners],
        "losers": [{"title": r["title"], "views": r["views"]} for r in losers],
        "winning_shapes": winning, "losing_shapes": losing,
        "winning_terms": win_terms, "losing_terms": lose_terms,
        "guidance": guidance,
        "note": "Views only: retention/CTR are Studio-only and are not claimed here.",
    }


def competitor_lessons() -> Dict[str, Any]:
    """Title/hook shapes among collected competitor videos, per niche.

    Reads ``competitor_videos`` (filled by `a10 refresh --niche ...` via the
    YouTube helper). Views are public; retention/CTR are not claimed.
    Outlier ratio (views vs the channel's own median) is the honest signal
    that a video beat its channel, not just that the channel is big.
    """
    init_db()
    with get_connection() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT niche_keyword, title, channel, views, outlier_ratio,"
            " duration_seconds FROM competitor_videos ORDER BY views DESC")]
    if not rows:
        return {"sample": 0, "ready": False,
                "note": "No competitor videos collected yet; run "
                        "`a10 refresh --niche \"<query>\"` first."}
    by_niche: Dict[str, Any] = {}
    for niche in sorted({r["niche_keyword"] for r in rows}):
        group = [r for r in rows if r["niche_keyword"] == niche]
        top = group[:max(1, len(group) // 3)]
        shapes = {name: round(sum(bool(re.search(p, r["title"], re.I))
                                   for r in top) / len(top), 2)
                  for name, p in SHAPES.items()}
        by_niche[niche] = {
            "sample": len(group),
            "top_titles": [{"title": r["title"], "channel": r["channel"],
                            "views": r["views"],
                            "outlier_ratio": r["outlier_ratio"]} for r in top[:3]],
            "top_shapes": {k: v for k, v in shapes.items() if v >= 0.34},
        }
    return {"sample": len(rows), "ready": True, "by_niche": by_niche,
            "note": "Views and outlier ratio only: retention/CTR are "
                    "Studio-only and are not claimed here."}
