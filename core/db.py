"""
The Ashoka-10 Engine (A10) - Persistent SQLite Database Subsystem
Stores debate sessions, ministry votes, scorecards, rubric version, and token/cost telemetry.
"""

import sqlite3
from pathlib import Path
from typing import Optional

from core.config import get_db_path, load_settings

DB_PATH = get_db_path()

DEBATES_EXTRA_COLUMNS = {
    "rubric_version": "TEXT",
    "prompt_tokens": "INTEGER NOT NULL DEFAULT 0",
    "completion_tokens": "INTEGER NOT NULL DEFAULT 0",
    "total_tokens": "INTEGER NOT NULL DEFAULT 0",
    "estimated_cost_usd": "REAL NOT NULL DEFAULT 0.0",
    "model_used": "TEXT",
    "gateway_mode": "TEXT",
    "evidence_json": "TEXT",
    "human_confirmed": "INTEGER NOT NULL DEFAULT 0",
    "handoff_path": "TEXT",
    "workspace_id": "TEXT NOT NULL DEFAULT 'default'",
    "user_id": "TEXT NOT NULL DEFAULT 'owner'",
}

MULTI_TENANT_TABLES = (
    "debates",
    "ministry_votes",
    "scorecards",
    "post_mortems",
    "competitor_videos",
    "a10_runs",
    "my_videos",
    "rubric_proposals",
)


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def _ensure_table_columns(cursor: sqlite3.Cursor, table: str, columns: dict) -> None:
    existing = {row[1] for row in cursor.execute(f"PRAGMA table_info({table})").fetchall()}
    for col_name, col_def in columns.items():
        if col_name not in existing:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")


def _ensure_multi_tenant_columns(cursor: sqlite3.Cursor) -> None:
    mt_cols = {
        "workspace_id": "TEXT NOT NULL DEFAULT 'default'",
        "user_id": "TEXT NOT NULL DEFAULT 'owner'",
    }
    for table in MULTI_TENANT_TABLES:
        _ensure_table_columns(cursor, table, mt_cols)


def init_db(db_path: Optional[Path] = None) -> None:
    """Initializes and safely migrates the relational schema for the A10 Engine."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS debates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            total_score INTEGER NOT NULL,
            winning_angle TEXT,
            archive_folder TEXT NOT NULL,
            rubric_version TEXT,
            prompt_tokens INTEGER NOT NULL DEFAULT 0,
            completion_tokens INTEGER NOT NULL DEFAULT 0,
            total_tokens INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
            model_used TEXT,
            gateway_mode TEXT
        )
        """)
        _ensure_table_columns(cursor, "debates", DEBATES_EXTRA_COLUMNS)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ministry_votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            debate_id INTEGER NOT NULL,
            ministry_id TEXT NOT NULL,
            ministry_name TEXT NOT NULL,
            round_num INTEGER NOT NULL,
            verdict TEXT NOT NULL,
            evidence TEXT,
            fatal_risk TEXT,
            alternative TEXT,
            score INTEGER,
            FOREIGN KEY (debate_id) REFERENCES debates (id)
        )
        """)
        vote_cols = {row[1] for row in cursor.execute("PRAGMA table_info(ministry_votes)").fetchall()}
        if "score" not in vote_cols:
            cursor.execute("ALTER TABLE ministry_votes ADD COLUMN score INTEGER")
        if "evidence_tag" not in vote_cols:
            cursor.execute("ALTER TABLE ministry_votes ADD COLUMN evidence_tag TEXT")
        if "weight_applied" not in vote_cols:
            cursor.execute("ALTER TABLE ministry_votes ADD COLUMN weight_applied REAL NOT NULL DEFAULT 1.0")

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS competitor_videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL UNIQUE,
            niche_keyword TEXT NOT NULL,
            title TEXT NOT NULL,
            channel_id TEXT,
            channel TEXT NOT NULL,
            views INTEGER NOT NULL DEFAULT 0,
            published_at TEXT,
            duration TEXT,
            duration_seconds INTEGER,
            channel_median_views REAL,
            outlier_ratio REAL,
            url TEXT,
            collected_at TEXT NOT NULL
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS a10_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            debate_id INTEGER,
            topic TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'full',
            rubric_version TEXT NOT NULL,
            predicted_score INTEGER NOT NULL,
            status TEXT NOT NULL,
            prompt_tokens INTEGER NOT NULL DEFAULT 0,
            completion_tokens INTEGER NOT NULL DEFAULT 0,
            total_tokens INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
            model_used TEXT,
            gateway_mode TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (debate_id) REFERENCES debates (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS my_videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            a10_run_id INTEGER,
            video_id TEXT UNIQUE,
            title TEXT NOT NULL,
            published_at TEXT,
            views INTEGER NOT NULL DEFAULT 0,
            impressions INTEGER NOT NULL DEFAULT 0,
            ctr_percent REAL,
            avg_view_duration_seconds INTEGER,
            retention_30s_percent REAL,
            video_format TEXT,
            duration_seconds INTEGER,
            source_csv TEXT,
            imported_at TEXT NOT NULL,
            FOREIGN KEY (a10_run_id) REFERENCES a10_runs (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS rubric_proposals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            base_rubric_version TEXT NOT NULL,
            proposed_version TEXT NOT NULL,
            sample_size INTEGER NOT NULL,
            spearman_rho REAL,
            spearman_p_value REAL,
            proposal_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING_APPROVAL',
            created_at TEXT NOT NULL,
            approved_at TEXT
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS scorecards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            debate_id INTEGER NOT NULL,
            dimension TEXT NOT NULL,
            weight INTEGER NOT NULL,
            awarded INTEGER NOT NULL,
            FOREIGN KEY (debate_id) REFERENCES debates (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS post_mortems (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            debate_id INTEGER NOT NULL,
            uploaded_date TEXT NOT NULL,
            ctr_actual REAL NOT NULL,
            avd_actual_seconds INTEGER NOT NULL,
            retention_30s_actual REAL NOT NULL,
            performance_tier TEXT NOT NULL,
            FOREIGN KEY (debate_id) REFERENCES debates (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ministry_reputation (
            ministry_id TEXT PRIMARY KEY,
            ministry_name TEXT NOT NULL,
            weight_multiplier REAL NOT NULL DEFAULT 1.0,
            correct_predictions INTEGER NOT NULL DEFAULT 0,
            false_predictions INTEGER NOT NULL DEFAULT 0
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS topic_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            niche TEXT NOT NULL DEFAULT 'history',
            format TEXT NOT NULL DEFAULT 'long',
            status TEXT NOT NULL DEFAULT 'QUEUED',
            scheduled_for TEXT,
            created_at TEXT NOT NULL
        )
        """)

        _ensure_table_columns(cursor, "my_videos", {
            "video_format": "TEXT", "duration_seconds": "INTEGER"})
        _ensure_multi_tenant_columns(cursor)

        cursor.execute("SELECT COUNT(*) FROM ministry_reputation")
        if cursor.fetchone()[0] == 0:
            ministries = load_settings().get("council", {}).get("ministries", [])
            seed = [
                (m["id"], m["name"], 1.2 if m["id"] == "11" else 1.0)
                for m in ministries
            ] or [
                ("01", "Historical Research", 1.0),
                ("02", "Script & Narration", 1.0),
                ("03", "Marketing & Psychology", 1.0),
                ("04", "Titles & Thumbnails", 1.0),
                ("05", "Retention & Editing", 1.0),
                ("06", "Production & Technology", 1.0),
                ("07", "Analytics & Growth", 1.0),
                ("08", "Monetization & Finance", 1.0),
                ("09", "Brand & Community", 1.0),
                ("10", "Competition & Innovation", 1.0),
                ("11", "Young Viewer", 1.2),
            ]
            cursor.executemany(
                "INSERT INTO ministry_reputation (ministry_id, ministry_name, weight_multiplier) VALUES (?, ?, ?)",
                seed,
            )
        conn.commit()
