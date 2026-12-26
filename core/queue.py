"""Weekly topic queue with duplicate guard + easy result recording.

Duplicate guard checks the queue, past debates and published videos, so a
topic that was already debated or uploaded is refused with a clear reason.
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.db import get_connection, init_db


def _norm(topic: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (topic or "").lower()).strip()


def _similar(a: str, b: str) -> bool:
    wa, wb = set(_norm(a).split()), set(_norm(b).split())
    if not wa or not wb:
        return False
    return len(wa & wb) / max(len(wa), len(wb)) >= 0.8


def find_duplicate(topic: str) -> Optional[Dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        for table, col in (("topic_queue", "topic"), ("debates", "topic"), ("my_videos", "title")):
            try:
                rows = conn.execute(f"SELECT {col} FROM {table}").fetchall()
            except Exception:
                continue
            for (existing,) in rows:
                if existing and _similar(topic, existing):
                    return {"duplicate_of": existing, "found_in": table}
    return None


def queue_add(topic: str, niche: str = "history", fmt: str = "long", allow_duplicate: bool = False) -> Dict[str, Any]:
    dup = None if allow_duplicate else find_duplicate(topic)
    if dup:
        return {"status": "DUPLICATE_BLOCKED", "topic": topic, **dup,
                "hint": "Pass --allow-duplicate only if this is a deliberate remake."}
    init_db()
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO topic_queue (topic, niche, format, status, created_at) VALUES (?, ?, ?, 'QUEUED', ?)",
            (topic, niche, fmt, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        return {"status": "QUEUED", "id": cur.lastrowid, "topic": topic, "niche": niche, "format": fmt}


def queue_list(limit: int = 50) -> List[Dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, topic, niche, format, status, scheduled_for, created_at "
            "FROM topic_queue ORDER BY id LIMIT ?", (limit,)
        ).fetchall()
    return [dict(zip(("id", "topic", "niche", "format", "status", "scheduled_for", "created_at"), r)) for r in rows]


def queue_plan_week(videos_per_week: int = 3, start: Optional[datetime] = None) -> Dict[str, Any]:
    """Assign queued topics to days of the coming week."""
    start = start or datetime.now(timezone.utc)
    queued = [q for q in queue_list() if q["status"] == "QUEUED"][: max(1, videos_per_week)]
    plan = []
    with get_connection() as conn:
        for i, item in enumerate(queued):
            day = (start + timedelta(days=i * max(1, 7 // max(1, videos_per_week)))).date().isoformat()
            conn.execute("UPDATE topic_queue SET status='SCHEDULED', scheduled_for=? WHERE id=?", (day, item["id"]))
            plan.append({**item, "status": "SCHEDULED", "scheduled_for": day})
        conn.commit()
    return {"status": "PLANNED", "scheduled": plan,
            "note": "Empty plan means the queue is empty: add topics with `a10 queue add \"...\"`." if not plan else ""}


def record_result(title: str, views: int, run_id: Optional[int] = None,
                  ctr_percent: Optional[float] = None, avd_seconds: Optional[int] = None,
                  retention_30s_percent: Optional[float] = None,
                  video_id: Optional[str] = None,
                  fmt: Optional[str] = None,
                  duration_seconds: Optional[int] = None) -> Dict[str, Any]:
    """One-command result entry for the learning loop (no CSV needed)."""
    init_db()
    with get_connection() as conn:
        if run_id is None:
            row = conn.execute(
                "SELECT id FROM a10_runs WHERE lower(topic)=lower(?) ORDER BY id DESC LIMIT 1", (title,)
            ).fetchone()
            run_id = row[0] if row else None
        cur = conn.execute(
            "INSERT INTO my_videos (a10_run_id, video_id, title, published_at, views, impressions, "
            "ctr_percent, avg_view_duration_seconds, retention_30s_percent, video_format, "
            "duration_seconds, source_csv, imported_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 'manual:a10 record-result', ?) "
            "ON CONFLICT(video_id) DO UPDATE SET views=excluded.views, ctr_percent=excluded.ctr_percent, "
            "video_format=COALESCE(excluded.video_format, my_videos.video_format), "
            "duration_seconds=COALESCE(excluded.duration_seconds, my_videos.duration_seconds)",
            (run_id, video_id, title, datetime.now(timezone.utc).date().isoformat(), int(views),
             ctr_percent, avd_seconds, retention_30s_percent,
             fmt or ('shorts' if duration_seconds and duration_seconds <= 180
                     else 'long' if duration_seconds else None),
             duration_seconds, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        paired = conn.execute(
            "SELECT COUNT(*) FROM my_videos WHERE a10_run_id IS NOT NULL").fetchone()[0]
    return {"status": "RECORDED", "title": title, "views": int(views), "linked_run_id": run_id,
            "paired_outcomes": paired,
            "rubric_proposal_ready": paired >= 30,
            "note": "At 30 paired outcomes `a10 recalibrate` can propose a rubric update (YES-gated)."}
