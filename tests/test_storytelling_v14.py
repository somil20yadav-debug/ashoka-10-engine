"""v1.4.0 storytelling layer: format skeleton (BORE+4S+Open-Close Loop),
device map before writing, heuristic audit after. Every device is checked
on every script; none is forced in, and skips carry a reason."""

from core.production import build_production_pack
from core.storytelling import DEVICES, audit_script, plan_storytelling

TOPIC = "POV: Your Boss Fired You in Front of Everyone — 10 Years Later, You Bought His Company"

STRONG_SCRIPT = (
    "Your boss fired you in front of everyone, and nobody said a word. "
    "He threw your cardboard box on the floor like garbage. "
    "Little did he know, that cardboard box would come back. "
    "You walked home with empty pockets and a burning question: why you? "
    "For years you worked nights, the cardboard box still under your bed, "
    "building in silence, but the secret grew. "
    "Meanwhile, his company was quietly drowning in debt. "
    "But then everything changed when the bank called in the loan. "
    "What he didn't know was that you already owned the debt. "
    "Ten years later, you walked into his office as the owner. "
    "He begged for one more chance, the same man who laughed at you. "
    "You placed the same cardboard box on his desk, finally. "
    "The box was empty, but your name was on the building now?"
)

FLAT_SCRIPT = (
    "This is the story of a man who had a job. "
    "He worked at a company for some years. "
    "Then he left the company and did other work. "
    "Later he had more money than before. "
    "He went back to the office one day. "
    "People there were surprised to see him. "
    "That is how the story ends."
)


def test_catalog_covers_reel_twelve_plus_supporting():
    names = {d["name"] for d in DEVICES}
    for expected in ("Easter Egg", "Running Gag", "Red Herring",
                     "Visual Metaphor", "False Lead", "Status Shift",
                     "Plant-Payoff", "Breaking the Fourth Wall",
                     "Parallel Storytelling", "MacGuffin", "Red Thread",
                     "Cold Open", "Foreshadowing", "Callback",
                     "Dramatic Irony", "Ticking Clock", "Cliffhanger",
                     "Want vs Need", "Midpoint Reversal"):
        assert expected in names


def test_plan_checks_every_device_and_pairs_plant_with_payoff():
    plan = plan_storytelling(TOPIC, scene_count=47, fmt="long")
    assert len(plan["devices"]) == len(DEVICES)
    by_id = {d["id"]: d for d in plan["devices"]}
    for core in ("cold_open", "plant_payoff", "red_thread", "status_shift"):
        assert by_id[core]["status"] == "planned"
    pp = by_id["plant_payoff"]
    assert pp["plant_scene"] < pp["payoff_scene"] <= 47
    # Tone-breaking devices are skipped with a reason, never forced.
    for skipped in plan["skipped"]:
        assert skipped["reason"]
    assert by_id["fourth_wall"]["status"] == "skipped"
    assert by_id["running_gag"]["status"] == "skipped"
    # Format skeleton rides along.
    assert set(plan["format"]["bore"]) == {
        "build_curiosity", "open_loop", "reveal_slowly", "end_strong"}
    assert plan["loop_segments"][0]["scenes"][0] == 1


def test_plan_shorts_light_mode():
    plan = plan_storytelling(TOPIC, scene_count=8, fmt="shorts")
    assert set(plan["planned"]) == {"cold_open", "plant_payoff"}
    assert all(s["reason"] for s in plan["skipped"])


def test_audit_finds_core_devices_in_strong_script():
    audit = audit_script(STRONG_SCRIPT, fmt="long", topic=TOPIC)
    assert audit["missing_core"] == []
    for core in ("cold_open", "plant_payoff", "status_shift"):
        assert core in audit["present"]
    assert audit["first_line_4s"]["subject_clear"]
    assert audit["first_line_4s"]["stakes_big"]
    assert "does not judge" in audit["heuristic_note"]


def test_audit_flags_flat_script():
    audit = audit_script(FLAT_SCRIPT, fmt="long", topic=TOPIC)
    assert audit["missing_core"], "flat script must miss core devices"
    assert audit["verdict"].startswith("REVISE")
    for device in audit["devices"]:
        if device["status"] != "present":
            assert device["reason"]


def test_pack_carries_storytelling_and_stays_matchsticks_shaped():
    pack = build_production_pack(TOPIC, script_text=STRONG_SCRIPT, fmt="long")
    assert pack["format"] == "matchsticks-pack"
    assert pack["version"] == 1
    assert pack["storytelling"]["plan"]["devices"]
    assert pack["storytelling"]["audit"]["present"]
    tagged = [s for s in pack["scenes"] if s.get("storytelling_devices")]
    assert tagged, "scenes should carry planned device tags"
    assert any("plant_payoff:plant" in s["storytelling_devices"]
               or "plant_payoff:payoff" in s["storytelling_devices"]
               for s in tagged)
    # Matchsticks scene contract untouched.
    for scene in pack["scenes"]:
        assert scene["text"] and scene["duration"] and scene["camera"]


def test_pack_without_script_plans_but_does_not_fake_audit():
    pack = build_production_pack(TOPIC, fmt="long")
    assert pack["storytelling"]["audit"] is None
    assert pack["storytelling"]["plan"]["planned"]


def test_writer_produces_full_five_minute_script_on_device_map():
    from core.storytelling import generate_script
    result = generate_script(TOPIC, minutes=5, fmt="long")
    assert result["word_count"] >= 650
    assert 4.5 <= result["estimated_minutes"] <= 5.6
    assert result["scene_count"] >= 10
    # Real narration, not the topic stuffed into template lines.
    assert TOPIC not in result["script_text"]
    assert "Hook:" not in result["script_text"]
    devices = [s["device"] for s in result["scenes"]]
    assert devices[0] == "cold_open"
    assert "plant_payoff:plant" in devices
    assert "plant_payoff:payoff" in devices
    assert result["audit"]["missing_core"] == []
    assert result["audit"]["verdict"] == "PASS"


def test_pack_write_script_end_to_end():
    pack = build_production_pack(TOPIC, fmt="long", write_script=True,
                                 minutes=5)
    assert pack["format"] == "matchsticks-pack"
    assert pack["storytelling"]["written_script"]["word_count"] >= 650
    assert pack["sentence_count"] >= 40
    assert pack["storytelling"]["audit"]["missing_core"] == []
