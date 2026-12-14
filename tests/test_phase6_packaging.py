import csv
import json
from pathlib import Path

from core import cli
from core.db import MULTI_TENANT_TABLES, get_connection, init_db


def test_all_data_tables_have_workspace_and_user_columns(isolated_paths):
    init_db()
    with get_connection() as conn:
        for table in MULTI_TENANT_TABLES:
            cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            assert "workspace_id" in cols, f"{table} missing workspace_id"
            assert "user_id" in cols, f"{table} missing user_id"


def test_workspace_and_user_propagation_on_debate_and_csv(isolated_paths, tmp_path, capsys):
    assert cli.main([
        "debate", "Workspace Test Topic", "--offline", "--workspace", "ws_alpha", "--user", "creator_1"
    ]) == 0
    capsys.readouterr()

    csv_file = tmp_path / "ws.csv"
    with open(csv_file, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Video ID", "Video title", "Views", "Impressions", "CTR", "Average view duration", "30s retention"])
        w.writerow(["ws_vid_1", "Workspace Test Topic", "25000", "200000", "5.5%", "4:10", "64%"])

    assert cli.main([
        "import-csv", str(csv_file), "--workspace", "ws_alpha", "--user", "creator_1"
    ]) == 0
    capsys.readouterr()

    with get_connection() as conn:
        d = conn.execute("SELECT workspace_id, user_id FROM debates ORDER BY id DESC LIMIT 1").fetchone()
        r = conn.execute("SELECT workspace_id, user_id FROM a10_runs ORDER BY id DESC LIMIT 1").fetchone()
        v = conn.execute("SELECT workspace_id, user_id FROM my_videos ORDER BY id DESC LIMIT 1").fetchone()
        assert (d["workspace_id"], d["user_id"]) == ("ws_alpha", "creator_1")
        assert (r["workspace_id"], r["user_id"]) == ("ws_alpha", "creator_1")
        assert (v["workspace_id"], v["user_id"]) == ("ws_alpha", "creator_1")


def test_setup_creates_env_only_when_missing(isolated_paths, tmp_path):
    env_file = tmp_path / ".env"
    ex_file = tmp_path / ".env.example"
    ex_file.write_text("DEFAULT_FRONTIER_MODEL=gemini/gemini-2.0-flash\n", encoding="utf-8")

    res1 = cli.run_setup(env_path=env_file, env_example_path=ex_file)
    assert res1["status"] == "ready"
    assert res1["env_action"] == "created_from_example"
    assert env_file.exists()

    env_file.write_text("CUSTOM_KEY=keep_me\n", encoding="utf-8")
    res2 = cli.run_setup(env_path=env_file, env_example_path=ex_file)
    assert res2["env_action"] == "already_exists"
    assert "keep_me" in env_file.read_text(encoding="utf-8")


def test_clear_cli_error_messages(isolated_paths, tmp_path, capsys):
    code = cli.main(["import-csv", str(tmp_path / "does_not_exist.csv")])
    assert code == 1
    out = capsys.readouterr().out
    assert "[A10 ERROR]" in out
    assert "CSV file not found" in out
