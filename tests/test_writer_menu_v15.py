"""v1.5.0: topic-driven writer + interactive menu.

Regression for the failure Somil caught on 2026-12-23: a 37-second tech
Short about DJ came back as 254 words of the hardcoded boss/cardboard-box
arc, with no DJ and no dialogue. The writer now builds from the topic,
honours characters/mode/language, and fits the asked duration; the
wizard asks one question at a time and lets the user decide the length.
"""

from core.cli import MENU
from core.production import build_production_pack
from core.storytelling import generate_script
from core.wizard import run_wizard

TECH_TOPIC = ("POV: DJ built an app in one night and a big company "
              "tried to buy it the next morning")
BOSS_TOPIC = ("POV: Your Boss Fired You in Front of Everyone — "
              "10 Years Later, You Bought His Company")


def test_37_second_short_fits_duration_character_and_dialogue():
    result = generate_script(TECH_TOPIC, seconds=37, fmt="shorts",
                             characters=["DJ"], mode="both",
                             language="english")
    # 37s at 140 wpm is ~86 words; +/-15% band.
    assert 73 <= result["word_count"] <= 99
    assert "DJ" in result["script_text"]
    assert 'DJ: "' in result["script_text"]  # a spoken dialogue line
    assert "app" in result["script_text"].lower()
    # The old hardcoded arc must not leak into a tech topic.
    assert "cardboard" not in result["script_text"].lower()
    assert "fired you" not in result["script_text"].lower()


def test_different_topic_gets_different_story_not_boss_arc():
    result = generate_script(
        "A lighthouse keeper in Goa finds a singing stone", minutes=5)
    text = result["script_text"].lower()
    assert "stone" in text and "lighthouse" in text
    assert "boss" not in text and "cardboard" not in text
    assert "Goa stood" not in result["script_text"]  # place is not hero


def test_boss_topic_still_works_from_its_own_elements():
    result = generate_script(BOSS_TOPIC, minutes=5)
    assert 650 <= result["word_count"] <= 800
    assert "boss" in result["script_text"].lower()
    assert "company" in result["script_text"].lower()
    assert result["audit"]["missing_core"] == []


def test_long_script_reaches_13_minutes_without_stopping_at_7():
    result = generate_script(BOSS_TOPIC, minutes=13)
    assert result["estimated_minutes"] >= 11.5
    assert result["word_count"] >= 1600
    # No exact line is repeated to pad the length.
    sentences = [s for scene in result["scenes"]
                 for s in scene["sentences"]]
    assert len(sentences) == len(set(sentences))


def test_dialogue_only_and_narration_only_modes():
    dialogue = generate_script(TECH_TOPIC, seconds=37, fmt="shorts",
                               characters=["DJ"], mode="dialogue")
    assert 'DJ: "' in dialogue["script_text"]
    assert all(line.startswith("DJ:") for line in
               dialogue["script_text"].splitlines())
    narration = generate_script(TECH_TOPIC, seconds=37, fmt="shorts",
                                characters=["DJ"], mode="narration")
    assert 'DJ: "' not in narration["script_text"]
    assert "DJ" in narration["script_text"]


def test_hindi_and_hinglish_scripts_carry_character_and_dialogue():
    hinglish = generate_script(TECH_TOPIC, seconds=60, fmt="shorts",
                               characters=["DJ"], mode="both",
                               language="hinglish")
    assert 'DJ: "' in hinglish["script_text"]
    assert "akela" in hinglish["script_text"]
    assert "offline templates" in hinglish["writer_note"]
    hindi = generate_script(TECH_TOPIC, seconds=60, fmt="shorts",
                            characters=["DJ"], mode="both",
                            language="hindi")
    assert 'DJ: "' in hindi["script_text"]
    assert "अकेला" in hindi["script_text"]
    assert "।." not in hindi["script_text"]


def test_menu_lists_wizard_and_story():
    assert "a10 wizard" in MENU
    assert "a10 story" in MENU


def test_wizard_asks_one_by_one_and_honours_choices():
    answers = iter(["2", "4", "2", "37", "1", "DJ", "3", "1"])
    printed = []
    out = run_wizard(input_fn=lambda prompt="": next(answers),
                     print_fn=printed.append,
                     discover_fn=lambda niche: {"topic_gaps": []})
    assert out["action"] == "script"
    sel = out["selections"]
    assert sel["niche"] == "tech"
    assert sel["format"] == "shorts" and sel["seconds"] == 37
    assert sel["characters"] == ["DJ"]
    assert sel["mode"] == "both" and sel["language"] == "english"
    assert 73 <= out["script"]["word_count"] <= 99
    assert 'DJ: "' in out["script"]["script_text"]
    questions = [p for p in printed if p.startswith("Question")]
    assert len(questions) == 8


def test_wizard_long_asks_minutes_not_fixed_length():
    answers = iter(["1", "A keeper finds a singing stone", "1", "3",
                    "2", "1", "1"])
    out = run_wizard(input_fn=lambda prompt="": next(answers),
                     print_fn=lambda *a: None)
    assert out["selections"]["minutes"] == 3
    assert 2.55 <= out["script"]["estimated_minutes"] <= 3.45


def test_pack_write_script_flags_keep_matchsticks_contract():
    pack = build_production_pack(
        TECH_TOPIC, fmt="shorts", write_script=True, seconds=37,
        characters=["DJ"], mode="both", language="english")
    assert pack["format"] == "matchsticks-pack"
    written = pack["storytelling"]["written_script"]
    assert written["characters"] == ["DJ"]
    assert written["mode"] == "both"
    assert 73 <= written["word_count"] <= 99
    for scene in pack["scenes"]:
        assert scene["text"] and scene["duration"] and scene["camera"]
