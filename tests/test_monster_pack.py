"""Monster-batch tests: menu, niche profiles, production pack, queue,
doctor, MCP bridge, refresh flag. Offline only, no keys, no network."""
import json

from core.cli import MENU, main
from core.doctor import run_doctor
from core.mcp_bridge import mcp_call, mcp_call_json
from core.niches import get_niche_profile, list_niches, ministry_mandate
from core.production import build_production_pack, plan_series, score_hook, style_lock
from core.queue import queue_add, queue_list, queue_plan_week, record_result


def test_menu_lists_real_commands():
    for cmd in ("debate", "pack", "queue", "doctor", "demo", "confirm"):
        assert f"a10 {cmd}" in MENU
    assert main(["menu"]) == 0
    assert main([]) == 0


def test_niche_profiles_change_ministry_questions():
    ids = {n["id"] for n in list_niches()}
    assert {"history", "stickman", "finance"} <= ids
    ministry = {"id": "01", "name": "Historical Research", "mandate": "Accuracy, sources"}
    hist = ministry_mandate(ministry, get_niche_profile("history"))
    stick = ministry_mandate(ministry, get_niche_profile("stickman"))
    assert "historical credibility" in hist.lower()
    assert "relatability" in stick.lower()
    assert hist != stick


def test_production_pack_scene_format_and_two_image_motion():
    style = style_lock("ref.png", "bright flat colours", "bold stickman, one red eye")
    pack = build_production_pack("Stickman gets rich", fmt="shorts", niche="stickman", style=style)
    assert pack["scene_format_version"] == "1.0"
    assert pack["style_lock"]["reference_image"] == "ref.png"
    assert all("bold stickman" in s["image_prompt"] for s in pack["scenes"])
    assert all(s["camera_movement"] and s["caption"] and s["seconds"] > 0 for s in pack["scenes"])
    motion = [s for s in pack["scenes"] if s["motion"] == "two_image"]
    assert motion and all("BEFORE" in s["image_prompt_before"] and "AFTER" in s["image_prompt_after"] for s in motion)
    assert "no video clips" in pack["motion_policy"]
    assert len(pack["packaging"]["titles"]) == 3
    assert len(pack["packaging"]["thumbnails"]) == 3
    assert all(t["mobile_check"]["readable_on_mobile"] in (True, False) for t in pack["packaging"]["titles"])
    assert 3 <= len(pack["series"]["parts"]) <= 5


def test_hook_scoring_and_series_bounds():
    assert score_hook("Why nobody noticed the 3 hidden signs?", "shorts")["score"] > \
        score_hook("This is a very long and slow introduction to the topic we will discuss today in detail", "shorts")["score"]
    assert len(plan_series("X", 99)["parts"]) == 5
    assert len(plan_series("X", 1)["parts"]) == 3


def test_queue_duplicate_guard_and_week_plan(tmp_path, monkeypatch):
    monkeypatch.setenv("A10_DB_PATH", str(tmp_path / "q.sqlite"))
    from core import db
    db.init_db(tmp_path / "q.sqlite")
    # queue module resolves DB via get_connection default; point it at tmp
    import core.queue as q
    orig = q.get_connection
    q.get_connection = lambda db_path=None: orig(tmp_path / "q.sqlite")
    try:
        assert queue_add("Alpha Topic One")["status"] == "QUEUED"
        assert queue_add("Alpha Topic One")["status"] == "DUPLICATE_BLOCKED"
        assert queue_add("Beta Topic Two")["status"] == "QUEUED"
        plan = queue_plan_week(2)
        assert len(plan["scheduled"]) == 2
        assert queue_list()[0]["status"] == "SCHEDULED"
        res = record_result("Alpha Topic One", views=1234)
        assert res["status"] == "RECORDED" and res["views"] == 1234
        assert res["rubric_proposal_ready"] is False  # honest: needs 30 paired
    finally:
        q.get_connection = orig


def test_doctor_reports_three_paths_and_cost():
    report = run_doctor()
    names = {c["check"] for c in report["checks"]}
    assert {"paid_api_path", "offline_path", "mcp_bridge"} <= names
    assert "total_estimated_cost_usd" in report["cost_report"]
    assert {n["id"] for n in report["niches_available"]} >= {"history", "stickman"}


def test_mcp_bridge_runs_real_pack_and_clear_errors():
    out = mcp_call("a10_pack", {"topic": "Nalanda", "format": "long"})
    assert out["scenes"] and out["schema_version"] == "2.0"
    err = json.loads(mcp_call_json("nope_tool", "{}"))
    assert "Unknown A10 MCP tool" in err["error"]


def test_refresh_flag_exists_on_recon():
    import inspect
    from core.youtube_recon import YouTubeCompetitorRecon
    assert "force_refresh" in inspect.signature(YouTubeCompetitorRecon.collect_competitor_videos).parameters
