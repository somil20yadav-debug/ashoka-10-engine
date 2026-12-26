"""Device catalog, format skeleton (BORE + 4S + Open-Close Loop), and the
storytelling plan: which device lands in which scene.

Split out of core/storytelling.py; import through core.storytelling.
"""


import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple


HEURISTIC_NOTE = (
    "Heuristic audit: it detects device-shaped beats from text cues and "
    "structure. It does not judge whether a line carries pain or feeling; "
    "that stays with the writer."
)

# ---------------------------------------------------------------------------
# Device catalog. ``tier``: core = expected in almost every long script;
# supporting = planned by default for long form; conditional = planned only
# when topic/script cues say the story fits, otherwise reported as skipped
# with ``skip_reason``. ``cues`` are regexes the audit looks for.
# ---------------------------------------------------------------------------
DEVICES: List[Dict[str, Any]] = [
    {"id": "cold_open", "name": "Cold Open", "tier": "core",
     "definition": "Start in the middle of action/tension, no setup first.",
     "placement": "scene 1",
     "skip_reason": "Almost never skipped: the first seconds decide the click-away.",
     "cues": [r"\b(suddenly|already|tonight|right now|in front of everyone|"
              r"the moment|before (he|she|you) could)\b"]},
    {"id": "plant_payoff", "name": "Plant-Payoff", "tier": "core",
     "definition": "Show a small detail early; it returns later for the big moment.",
     "placement": "plant in first quarter, payoff in last quarter",
     "skip_reason": "Almost never skipped: without it the ending has no weight.",
     "cues": []},  # structural: repeated distinctive detail early + late
    {"id": "red_thread", "name": "Red Thread", "tier": "core",
     "definition": "One object, line, or idea repeats and ties every part together.",
     "placement": "recurring across all thirds of the script",
     "skip_reason": "Almost never skipped: it is what makes scenes feel like one story.",
     "cues": []},  # structural: motif present in every third
    {"id": "status_shift", "name": "Status Shift", "tier": "core",
     "definition": "Power/position flips: low to high or high to low.",
     "placement": "setup low in first half, flip in second half",
     "skip_reason": "Almost never skipped in long form: the flip is the arc.",
     "cues": [r"\b(fired|humiliat\w+|nobody|powerless|beg\w*|laughed at)\b",
              r"\b(owner|bought|boss now|in charge|rich|respected|feared)\b"]},
    {"id": "foreshadowing", "name": "Foreshadowing", "tier": "supporting",
     "definition": "An early hint that the ending was coming.",
     "placement": "first third",
     "skip_reason": "Skipped only for pure surprise endings with no setup.",
     "cues": [r"\b(one day|years later|would (one day|later)|little did|"
              r"nobody knew|what (he|she|they) didn'?t know)\b"]},
    {"id": "callback", "name": "Callback", "tier": "supporting",
     "definition": "An early line/detail returns at the end with new meaning.",
     "placement": "plant early, callback in final scenes",
     "skip_reason": "Skipped when the ending must stay completely new.",
     "cues": []},  # structural: repeated phrase early + late
    {"id": "midpoint_reversal", "name": "Midpoint Reversal", "tier": "supporting",
     "definition": "Halfway, the story turns: what looked true flips.",
     "placement": "around the middle scene",
     "skip_reason": "Skipped for straight-line explainers with no turn.",
     "cues": [r"\b(but then|until|everything changed|the truth was|"
              r"that'?s when|turned out)\b"]},
    {"id": "cliffhanger", "name": "Cliffhanger", "tier": "supporting",
     "definition": "End (or part-end) on an unresolved question.",
     "placement": "final scene / part break",
     "skip_reason": "Skipped when the video must fully close its promise.",
     "cues": [r"\?\s*$", r"\b(next time|what happened next|to be continued)\b"]},
    {"id": "visual_metaphor", "name": "Visual Metaphor", "tier": "supporting",
     "definition": "Show the feeling as an image instead of saying it.",
     "placement": "emotional beats; written into the image prompt",
     "skip_reason": "Skipped when scenes are literal documentary evidence.",
     "cues": [r"\b(like a|as if|mirror|shadow|fire|storm|weight on|"
              r"empty (chair|room|plate)|closed door)\b"]},
    {"id": "easter_egg", "name": "Easter Egg", "tier": "conditional",
     "definition": "A hidden detail only sharp viewers notice and feel rewarded by.",
     "placement": "background of an early/mid scene",
     "skip_reason": "Needs a series or returning audience to reward; skipped for standalone.",
     "fit_cues": [r"\b(part \d|series|episode|season)\b"],
     "cues": [r"\b(hidden|in the background|if you look closely|sharp viewers)\b"]},
    {"id": "running_gag", "name": "Running Gag", "tier": "conditional",
     "definition": "A joke repeated with a small twist until repetition is the joke.",
     "placement": "recurring, at least three beats",
     "skip_reason": "Comedy device; forcing it into a pain/revenge story breaks the tone.",
     "fit_cues": [r"\b(comedy|funny|joke|gag|humou?r)\b"],
     "cues": [r"\b(again\?|every single time|as always|once again)\b"]},
    {"id": "red_herring", "name": "Red Herring", "tier": "conditional",
     "definition": "A false clue that sends viewers after the wrong suspect/truth.",
     "placement": "first half, exposed before the real reveal",
     "skip_reason": "Needs a mystery/reveal structure; skipped for straight stories.",
     "fit_cues": [r"\b(mystery|secret|who|killer|betray\w*|hidden|truth)\b"],
     "cues": [r"\b(everyone (thought|blamed)|the obvious suspect|"
              r"looked guilty|all signs pointed)\b"]},
    {"id": "false_lead", "name": "False Lead", "tier": "conditional",
     "definition": "A scene opens as if about one thing, then flips to another.",
     "placement": "opening or a mid-story scene start",
     "skip_reason": "Skipped when the opening must be brutally direct.",
     "fit_cues": [r"\b(reveal|twist|secret|nobody knew|turned out)\b"],
     "cues": [r"\b(it looked like|seemed like|you'?d think|at first)\b"]},
    {"id": "fourth_wall", "name": "Breaking the Fourth Wall", "tier": "conditional",
     "definition": "A character speaks directly to the audience.",
     "placement": "hook or a single deliberate beat",
     "skip_reason": "Breaks immersion; skipped in serious/pain stories unless deliberate.",
     "fit_cues": [r"\b(comedy|direct|audience|you watching)\b"],
     "cues": [r"\b(you'?re watching|yes, you|dear viewer|look at the camera)\b"]},
    {"id": "parallel_storytelling", "name": "Parallel Storytelling", "tier": "conditional",
     "definition": "Two timelines/stories cut together; one explains the other's emotion.",
     "placement": "alternating blocks across the script",
     "skip_reason": "Needs two timelines or two characters worth cutting between.",
     "fit_cues": [r"\b(years later|meanwhile|back then|two|both|brother|sister)\b"],
     "cues": [r"\b(meanwhile|back then|years (earlier|later)|at the same time)\b"]},
    {"id": "macguffin", "name": "MacGuffin", "tier": "conditional",
     "definition": "The object everyone chases; the chase matters more than the object.",
     "placement": "introduced early, chased throughout",
     "skip_reason": "Needs a chase object; skipped when the goal is a person or a truth.",
     "fit_cues": [r"\b(company|file|document|key|treasure|contract|deed|machine)\b"],
     "cues": [r"\b(everyone wanted|chased|hunted for|the only copy)\b"]},
    {"id": "dramatic_irony", "name": "Dramatic Irony", "tier": "conditional",
     "definition": "Viewers know something the character does not; tension from the gap.",
     "placement": "reveal to viewer before the character learns it",
     "skip_reason": "Needs a secret the audience can hold; skipped otherwise.",
     "fit_cues": [r"\b(secret|didn'?t know|already (owned|knew)|hidden)\b"],
     "cues": [r"\b(what (he|she|they) didn'?t know|already (owned|knew)|"
              r"little did (he|she|they) know)\b"]},
    {"id": "ticking_clock", "name": "Ticking Clock", "tier": "conditional",
     "definition": "A deadline that forces pace: before X happens, or time runs out.",
     "placement": "stated early, pressure rises to the end",
     "skip_reason": "Needs a real deadline; a fake one feels cheap.",
     "fit_cues": [r"\b(deadline|before|days left|hours|countdown|expires)\b"],
     "cues": [r"\b(\d+ (days|hours|minutes) (left|to)|deadline|before it'?s too late|"
              r"time was running out)\b"]},
    {"id": "want_vs_need", "name": "Want vs Need", "tier": "conditional",
     "definition": "The hero chases what he wants; the story gives him what he needs.",
     "placement": "want stated early, need lands at the end",
     "skip_reason": "Needs a character arc; skipped for pure information videos.",
     "fit_cues": [r"\b(pov|revenge|prove|respect|family|love|forgive)\b"],
     "cues": [r"\b(all (he|she|you) wanted|what (he|she|you) (really )?needed|"
              r"not (money|revenge) but)\b"]},
]

DEVICE_BY_ID = {d["id"]: d for d in DEVICES}
CORE_LONG = [d["id"] for d in DEVICES if d["tier"] == "core"]
CORE_SHORT = ["cold_open", "plant_payoff"]

FORMAT_SKELETON = {
    "bore": {
        "build_curiosity": "First line opens a question the viewer needs answered.",
        "open_loop": "Promise the payoff, withhold it; name what is coming.",
        "reveal_slowly": "Answer in layers; each answer opens the next question.",
        "end_strong": "Payoff lands, then one line that reframes the whole story.",
    },
    "four_s_first_line": {
        "subject": "Who/what is clear in the first line.",
        "stakes": "Why it matters is big and immediate.",
        "simple": "Plain words, no jargon.",
        "superclear": "One short sentence a viewer gets in two seconds.",
    },
    "open_close_loop": "Open a question, close it, open a new one; never leave a stretch with no open question.",
}


def _fmt(fmt: str) -> str:
    return "shorts" if str(fmt).lower().startswith("short") else "long"


def _scene_at(fraction: float, scene_count: int) -> int:
    return max(1, min(scene_count, round(fraction * scene_count) or 1))


def _fits(device: Dict[str, Any], text: str) -> bool:
    return any(re.search(p, text, re.I) for p in device.get("fit_cues", []))


def plan_storytelling(topic: str, scene_count: int = 47, fmt: str = "long",
                      script_text: Optional[str] = None) -> Dict[str, Any]:
    """Device map before writing: every device checked, none forced.

    Returns the format skeleton, loop segments over the scene range, and a
    per-device entry: ``planned`` with scene placement (plant paired with
    payoff), or ``skipped`` with the reason. Shorts get a light mode: only
    the hook devices are expected.
    """
    fmt = _fmt(fmt)
    n = max(1, int(scene_count))
    haystack = f"{topic}\n{script_text or ''}"
    core = CORE_LONG if fmt == "long" else CORE_SHORT

    # Loop segments: roughly one open-close loop per quarter (long) so no
    # stretch runs without an open question.
    seg_count = 4 if fmt == "long" else 2
    segments = []
    for i in range(seg_count):
        start = _scene_at(i / seg_count, n) if i else 1
        end = _scene_at((i + 1) / seg_count, n)
        segments.append({
            "segment": i + 1, "scenes": [start, max(start, end)],
            "job": ("Cold open + 4S first line; open the main question."
                    if i == 0 else
                    "Close the previous question, open a bigger one."
                    if i < seg_count - 1 else
                    "Payoff + end strong; final line reframes the story."),
        })

    placements = {
        "cold_open": {"scenes": [1]},
        "plant_payoff": {"plant_scene": _scene_at(0.12, n),
                         "payoff_scene": _scene_at(0.88, n)},
        "red_thread": {"scenes": [_scene_at(f, n) for f in (0.1, 0.5, 0.9)]},
        "status_shift": {"low_scene": _scene_at(0.15, n),
                         "flip_scene": _scene_at(0.8, n)},
        "foreshadowing": {"scenes": [_scene_at(0.2, n)]},
        "callback": {"plant_scene": _scene_at(0.1, n),
                     "payoff_scene": n},
        "midpoint_reversal": {"scenes": [_scene_at(0.5, n)]},
        "cliffhanger": {"scenes": [n]},
        "visual_metaphor": {"scenes": [_scene_at(f, n) for f in (0.25, 0.75)]},
        "parallel_storytelling": {"scenes": [_scene_at(f, n) for f in (0.2, 0.45, 0.7)]},
        "want_vs_need": {"want_scene": _scene_at(0.15, n), "need_scene": n},
    }

    devices = []
    for d in DEVICES:
        if d["id"] in core:
            status, reason = "planned", "Core device for this format."
        elif fmt == "shorts":
            status, reason = "skipped", "Light mode for Shorts: hook devices only."
        elif d["tier"] == "supporting":
            status, reason = "planned", "Supporting device for long form."
        elif _fits(d, haystack):
            status, reason = "planned", "Story cues fit this device."
        else:
            status, reason = "skipped", d["skip_reason"]
        entry = {"id": d["id"], "name": d["name"], "tier": d["tier"],
                 "definition": d["definition"], "status": status,
                 "reason": reason, "placement": d["placement"]}
        if status == "planned":
            entry.update(placements.get(d["id"],
                                        {"scenes": [_scene_at(0.3, n)]}))
        devices.append(entry)

    return {
        "format": FORMAT_SKELETON,
        "video_format": fmt,
        "scene_count": n,
        "loop_segments": segments,
        "devices": devices,
        "planned": [d["id"] for d in devices if d["status"] == "planned"],
        "skipped": [{"id": d["id"], "reason": d["reason"]}
                    for d in devices if d["status"] == "skipped"],
        "rule": "Check every device on every script; force none. "
                "Core devices missing from a long script are a defect.",
    }

