"""v1.3.0 hook scoring + packaging: strong POV hooks score high, weak
hooks score low, cap stays 95; tags and thumbnail prompts are
topic-specific instead of generic/template filler."""
from core.production import (
    build_production_pack,
    generate_tags,
    score_hook,
    style_lock,
    thumbnail_overlay_words,
)

BOSS = "POV: Your Boss Mocks Your Old Car — You Own the Building His Office Rents"
SCRIPT = ("Every morning, your boss laughs at your old car in the parking lot. "
          "What he does not know is that his company pays rent to you.")


def test_strong_pov_hooks_score_high():
    for hook in (
        "POV: Your boss mocked your old car — nobody knew you owned the building",
        "POV: Your wife left you for a rich man — his company was already yours",
        BOSS,
    ):
        result = score_hook(hook)
        assert result["score"] >= 75, (hook, result)
        assert result["score"] <= 95  # cap: never inflated to a fake 100
        assert any("POV" in r for r in result["reasons"])
        assert any("stake" in r for r in result["reasons"])


def test_weak_hooks_score_low():
    for hook in (
        "An interesting story about history",
        "Some things happened in the past",
        "This is a very long and slow introduction to the topic "
        "we will discuss today in detail",
        "Welcome to my channel, today we will talk about stuff",
    ):
        assert score_hook(hook)["score"] <= 30, hook
    weak_shorts = score_hook(
        "This is a very long and slow introduction to the topic "
        "we will discuss today in detail", "shorts")
    assert weak_shorts["score"] < 30


def test_specific_numbers_and_names_count():
    specific = score_hook("In 1947, Ramesh hid 3 letters nobody was meant to read")
    vague = score_hook("Long ago, someone hid some letters somewhere")
    assert specific["score"] > vague["score"] + 20
    assert any("number" in r for r in specific["reasons"])
    assert any("name" in r for r in specific["reasons"])
    # Title Case is not a specific name.
    assert not any("name" in r for r in score_hook(BOSS)["reasons"])


def test_tags_are_topic_specific_not_generic():
    pack = build_production_pack(BOSS, script_text=SCRIPT, niche="stickman")
    tags = pack["tags"]
    assert "documentary" not in tags and "mystery" not in tags
    assert any("boss" in t and "car" in t for t in tags)
    assert any("building" in t for t in tags)
    assert "pov animated story" in tags
    assert len(tags) == len(set(tags)) and 5 <= len(tags) <= 12

    history_tags = generate_tags("The Dyatlov Pass Incident", "history")
    assert "documentary" not in history_tags and "mystery" not in history_tags
    assert any("dyatlov" in t for t in history_tags)


def test_thumbnail_prompt_is_specific():
    style = style_lock("", "bright flat colours", "bold stickman, one red eye")
    pack = build_production_pack(BOSS, script_text=SCRIPT,
                                 niche="stickman", style=style)
    spec = pack["thumbnail_spec"]
    assert spec["overlay_text"] == "YOU OWN IT"
    assert 2 <= len(spec["overlay_text"].split()) <= 3
    prompt = spec["prompt"]
    assert "bold stickman, one red eye" in prompt          # character
    assert "humiliation" in prompt                          # emotion
    assert "office" in prompt                               # setting
    assert "Contrast:" in prompt and "dark" in prompt       # contrast
    assert '"YOU OWN IT"' in prompt                         # exact overlay words
    assert "topic:" not in prompt                           # not a template
    assert pack["thumbnail_ideas"][0] == prompt
    for thumb in pack["packaging"]["thumbnails"]:
        assert thumb["overlay_text"] == "YOU OWN IT"
        assert thumb["mobile_check"]["readable_on_mobile"] is True


def test_overlay_words_come_from_the_reversal():
    assert thumbnail_overlay_words(BOSS) == "YOU OWN IT"
    assert thumbnail_overlay_words(
        "POV: Your wife left you for a rich man — his company was already yours"
    ) in ("ALREADY YOURS", "SHE LEFT YOU")
    overlay = thumbnail_overlay_words("The Dyatlov Pass Incident")
    assert overlay == "DYATLOV PASS INCIDENT"
    assert 2 <= len(overlay.split()) <= 3
