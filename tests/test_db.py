import sqlite3

from core.db import get_connection, init_db
from core.engine import Ashoka10Engine


def test_db_initializes_in_wal_mode_and_migrates_legacy_debates(tmp_path):
    legacy_db = tmp_path / "legacy.sqlite"
    with sqlite3.connect(legacy_db) as conn:
        conn.execute("""
            CREATE TABLE debates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                total_score INTEGER NOT NULL,
                winning_angle TEXT,
                archive_folder TEXT NOT NULL
            )
        """)
        conn.execute(
            "INSERT INTO debates (topic, created_at, status, total_score, winning_angle, archive_folder) "
            "VALUES ('Old Topic', '2026-01-01 00:00', 'GREENLIT', 88, 'Angle', 'records/old')"
        )
        conn.commit()

    init_db(legacy_db)

    with get_connection(legacy_db) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert mode.lower() == "wal"
        cols = {row[1] for row in conn.execute("PRAGMA table_info(debates)").fetchall()}
        assert {"rubric_version", "prompt_tokens", "completion_tokens", "total_tokens", "estimated_cost_usd"}.issubset(cols)
        rows = conn.execute("SELECT * FROM debates").fetchall()
        assert len(rows) == 1
        assert rows[0]["topic"] == "Old Topic"


def test_engine_run_persists_rubric_version_votes_and_scorecard(isolated_paths):
    engine = Ashoka10Engine(offline_only=True)
    res = engine.run_debate("Test Historical Topic", offline=True)

    assert res["rubric_version"] == "1.0.0"
    with get_connection() as conn:
        debate = conn.execute("SELECT * FROM debates ORDER BY id DESC LIMIT 1").fetchone()
        assert debate["topic"] == "Test Historical Topic"
        assert debate["rubric_version"] == "1.0.0"
        assert debate["gateway_mode"] == "deterministic_fallback"
        assert debate["total_tokens"] == 0

        votes = conn.execute("SELECT * FROM ministry_votes WHERE debate_id = ?", (debate["id"],)).fetchall()
        assert len(votes) == 7

        sc_rows = conn.execute("SELECT * FROM scorecards WHERE debate_id = ?", (debate["id"],)).fetchall()
        assert len(sc_rows) == 7
