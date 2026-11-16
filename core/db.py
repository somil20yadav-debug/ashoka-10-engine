"""
The Ashoka-10 Engine (A10) - Persistent SQLite Database Subsystem
Stores debate sessions, round-by-round transcripts, scorecards, and dynamic reputation weights.
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "records" / "ashoka10.sqlite"

def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=20.0)
    conn.row_factory = sqlite3.Row
    # Bulletproof WAL mode: prevents database locks and speeds up concurrent writes
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def init_db():
    """Initializes the relational schema for the A10 Engine."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Debates Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS debates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            total_score INTEGER NOT NULL,
            winning_angle TEXT,
            archive_folder TEXT NOT NULL
        )
        """)
        
        # Ministry Votes Table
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
            FOREIGN KEY (debate_id) REFERENCES debates (id)
        )
        """)

        # Scorecards Table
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

        # Post-Mortem Feedback Loop Table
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

        # Ministry Reputation Weights Table (Self-learning memory)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ministry_reputation (
            ministry_id TEXT PRIMARY KEY,
            ministry_name TEXT NOT NULL,
            weight_multiplier REAL NOT NULL DEFAULT 1.0,
            correct_predictions INTEGER NOT NULL DEFAULT 0,
            false_predictions INTEGER NOT NULL DEFAULT 0
        )
        """)

        # Seed initial ministry weights if empty
        cursor.execute("SELECT COUNT(*) FROM ministry_reputation")
        if cursor.fetchone()[0] == 0:
            ministries_seed = [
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
                ("11", "The Impostor (Bored Viewer)", 1.2)  # Higher weight for ruthless red-team
            ]
            cursor.executemany(
                "INSERT INTO ministry_reputation (ministry_id, ministry_name, weight_multiplier) VALUES (?, ?, ?)",
                ministries_seed
            )
        conn.commit()

init_db()
