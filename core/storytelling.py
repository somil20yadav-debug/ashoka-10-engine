"""Storytelling layer: format skeleton, device map, and script audit.

Format first (the frame that holds retention):
  * BORE  - Build curiosity, Open loop, Reveal slowly, End strong.
  * 4S    - first line: Subject clear, Stakes big, Simple words,
            Superclear short sentence.
  * Open-Close Loop - open a question, close it, open a new one.

Devices second (what creates the hook, the pain, and the lines):
every script is CHECKED against the full device catalog, but devices are
never forced in. Four devices are core for long form (Cold Open,
Plant-Payoff, Red Thread, Status Shift); the rest are planned only where
the story fits, and anything left out is reported with a reason instead
of silently missing.

Two entry points:
  * ``plan_storytelling``  - before writing: format skeleton + device map
    (which device lands in which scene; plant scene paired with payoff).
  * ``audit_script``       - after writing: which devices are actually
    present, where, which are missing, and where a loop breaks.

Honesty rule: the audit is a heuristic over text cues and structure. It
can tell whether a device-shaped beat exists; it cannot tell whether a
line carries pain or feeling. That judgement stays with the writer, and
every audit report says so.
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


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
_STOP = set("the a an and or but of to in on at for with was were is are be "
            "been he she they you his her their him them it its this that "
            "had has have not no yes when then than so as by from into out "
            "one two all who what why how".split())


def _sentences(script_text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", script_text)
            if s.strip()]


def _scene_groups(sentences: List[str], scene_count: Optional[int]) -> List[List[str]]:
    if not sentences:
        return []
    if scene_count:
        n = scene_count
    elif len(sentences) >= 40:  # long script: ~4 sentences per main scene
        n = min(60, round(len(sentences) / 4))
    else:  # short script: finer groups so structure stays visible
        n = max(1, -(-len(sentences) // 2))
    n = max(1, min(n, len(sentences)))
    per = len(sentences) / n
    return [sentences[int(i * per):int((i + 1) * per)] or [sentences[-1]]
            for i in range(n)]


def _distinctive_words(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z][a-z'-]{3,}", text.lower())
            if w not in _STOP]


def _cue_hits(device: Dict[str, Any], scenes: List[List[str]]) -> List[Dict[str, Any]]:
    hits = []
    for i, scene in enumerate(scenes, 1):
        text = " ".join(scene)
        if any(re.search(p, text, re.I) for p in device["cues"]):
            hits.append({"scene": i, "evidence": text[:160]})
    return hits


def _repeated_detail(scenes: List[List[str]]) -> Optional[Dict[str, Any]]:
    """A distinctive word planted in the first quarter, back in the last."""
    n = len(scenes)
    if n < 4:
        return None
    first_q = max(1, n // 4)
    last_q_start = n - max(1, n // 4)
    early = Counter(w for s in scenes[:first_q] for w in _distinctive_words(" ".join(s)))
    late = Counter(w for s in scenes[last_q_start:] for w in _distinctive_words(" ".join(s)))
    shared = [w for w in early if w in late]
    if not shared:
        return None
    word = max(shared, key=lambda w: early[w] + late[w])
    plant = next(i for i, s in enumerate(scenes, 1)
                 if word in _distinctive_words(" ".join(s)))
    payoff = max(i for i, s in enumerate(scenes, 1)
                 if word in _distinctive_words(" ".join(s)))
    return {"detail": word, "plant_scene": plant, "payoff_scene": payoff}


def _motif_across_thirds(scenes: List[List[str]]) -> Optional[Dict[str, Any]]:
    n = len(scenes)
    if n < 3:
        return None
    thirds = [scenes[:n // 3 or 1], scenes[n // 3:2 * n // 3 or n // 3 + 1],
              scenes[2 * n // 3:]]
    sets = [set(w for s in t for w in _distinctive_words(" ".join(s)))
            for t in thirds]
    shared = sets[0] & sets[1] & sets[2]
    if not shared:
        return None
    counts = Counter(w for s in scenes for w in _distinctive_words(" ".join(s)))
    word = max(shared, key=lambda w: counts[w])
    return {"motif": word, "mentions": counts[word]}


def _first_line_check(line: str) -> Dict[str, Any]:
    words = line.split()
    return {
        "line": line,
        "subject_clear": bool(re.search(
            r"\b(you|he|she|they|man|woman|boy|girl|boss|father|mother)\b",
            line, re.I)) or bool(re.search(r"\b[A-Z][a-z]+\b", line[1:])),
        "stakes_big": bool(re.search(
            r"\b(fired|killed|died|lost|everything|never|secret|truth|"
            r"million|crore|years|nobody|everyone|last|first)\b", line, re.I)),
        "simple": not any(len(w) > 14 for w in words),
        "superclear": 3 <= len(words) <= 16,
        "word_count": len(words),
    }


def audit_script(script_text: str, fmt: str = "long",
                 scene_count: Optional[int] = None,
                 topic: str = "") -> Dict[str, Any]:
    """Audit a written script against format + every device.

    Each device is reported ``present`` (with scene evidence),
    ``missing_core`` (a defect in long form), or ``not_detected``
    (optional; reason given). Loop breaks and first-line (4S) failures are
    listed separately. Heuristic only - see ``HEURISTIC_NOTE``.
    """
    fmt = _fmt(fmt)
    sentences = _sentences(script_text or "")
    scenes = _scene_groups(sentences, scene_count)
    n = len(scenes)
    core = CORE_LONG if fmt == "long" else CORE_SHORT
    plan = plan_storytelling(topic, n or 1, fmt, script_text)
    planned_ids = set(plan["planned"])

    results: List[Dict[str, Any]] = []
    for d in DEVICES:
        hits = _cue_hits(d, scenes)
        extra: Dict[str, Any] = {}
        if d["id"] == "plant_payoff":
            detail = _repeated_detail(scenes)
            if detail:
                hits = [{"scene": detail["plant_scene"], "evidence": detail["detail"]},
                        {"scene": detail["payoff_scene"], "evidence": detail["detail"]}]
                extra = detail
        elif d["id"] == "callback":
            detail = _repeated_detail(scenes)
            if detail and detail["payoff_scene"] >= max(1, n - 1):
                hits = [{"scene": detail["payoff_scene"], "evidence": detail["detail"]}]
                extra = detail
        elif d["id"] == "red_thread":
            motif = _motif_across_thirds(scenes)
            if motif:
                hits = [{"scene": 1, "evidence": motif["motif"]}]
                extra = motif
        elif d["id"] == "cold_open" and scenes:
            first = " ".join(scenes[0])
            setup_only = bool(re.match(
                r"(?i)^(in \d{4}|long ago|once upon|this is the story of|"
                r"let me tell you|today we)", first.strip()))
            if not setup_only and re.search(
                    r"(!|\?|\b(fired|died|killed|ran|fell|burn\w*|scream\w*|"
                    r"threw|slammed|walked out|in front of)\b)", first, re.I):
                hits = [{"scene": 1, "evidence": first[:160]}]
        elif d["id"] == "status_shift":
            low = [h for h in hits if re.search(DEVICE_BY_ID["status_shift"]["cues"][0],
                                                h["evidence"], re.I)]
            high = [h for h in hits if re.search(DEVICE_BY_ID["status_shift"]["cues"][1],
                                                 h["evidence"], re.I)]
            if not (low and high):
                hits = []
            else:
                extra = {"low_scene": low[0]["scene"], "flip_scene": high[-1]["scene"]}
        elif d["id"] == "midpoint_reversal" and hits:
            mid = [h for h in hits if abs(h["scene"] - n / 2) <= max(2, n / 4)]
            hits = mid
        elif d["id"] == "cliffhanger" and scenes:
            last = " ".join(scenes[-1])
            hits = ([{"scene": n, "evidence": last[:160]}]
                    if re.search(r"(\?|next|tomorrow|coming|wait)\s*[.!]?\s*$",
                                 last.strip(), re.I) else [])

        if hits:
            status = "present"
        elif d["id"] in core:
            status = "missing_core"
        else:
            status = "not_detected"
        entry = {"id": d["id"], "name": d["name"], "tier": d["tier"],
                 "status": status, "planned": d["id"] in planned_ids,
                 "evidence": hits[:4]}
        entry.update(extra)
        if status != "present":
            entry["reason"] = (d["skip_reason"] if d["id"] not in planned_ids
                               else "Planned for this story but not detected in the text.")
        results.append(entry)

    # Loop audit: a question (or promise) should be open in every segment.
    seg_count = 4 if fmt == "long" else 2
    loop_breaks = []
    for i in range(seg_count):
        lo = int(i * n / seg_count)
        hi = int((i + 1) * n / seg_count) or n
        chunk = " ".join(s for scene in scenes[lo:hi] for s in scene)
        if n >= seg_count and not re.search(
                r"(\?|\b(but|until|secret|truth|why|what|who|next|promise|"
                r"wait|coming)\b)", chunk, re.I):
            loop_breaks.append({"segment": i + 1, "scenes": [lo + 1, hi],
                                "problem": "No open question in this stretch; "
                                           "viewers can leave here."})

    first_line = _first_line_check(sentences[0]) if sentences else {}
    missing_core = [r["id"] for r in results if r["status"] == "missing_core"]
    return {
        "heuristic_note": HEURISTIC_NOTE,
        "video_format": fmt,
        "scene_count": n,
        "sentence_count": len(sentences),
        "first_line_4s": first_line,
        "bore": {
            "build_curiosity": bool(first_line.get("stakes_big")),
            "open_loop": not loop_breaks,
            "reveal_slowly": True,  # structural proxy: loops spread over segments
            "end_strong": bool(sentences and re.search(
                r"(!|\?|\b(never|always|finally|truth|yours|mine|home)\b)",
                sentences[-1], re.I)),
        },
        "loop_breaks": loop_breaks,
        "devices": results,
        "present": [r["id"] for r in results if r["status"] == "present"],
        "missing_core": missing_core,
        "verdict": ("PASS" if not missing_core and not loop_breaks
                    else "REVISE: core device or loop missing - fix the script "
                         "before production."),
    }


def storytelling_for_pack(topic: str, scenes: Sequence[Dict[str, Any]],
                          fmt: str = "long",
                          script_text: Optional[str] = None) -> Dict[str, Any]:
    """Plan + (when a script exists) audit, shaped for the production pack."""
    plan = plan_storytelling(topic, len(scenes) or 1, fmt, script_text)
    out: Dict[str, Any] = {"plan": plan}
    if script_text:
        out["audit"] = audit_script(script_text, fmt,
                                    scene_count=len(scenes) or None,
                                    topic=topic)
    else:
        out["audit"] = None
        out["audit_note"] = "No script yet: write to the device map, then audit."
    return out


def annotate_scenes(scenes: List[Dict[str, Any]],
                    plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Tag each scene with the planned devices landing in it (in place)."""
    for scene in scenes:
        scene.setdefault("storytelling_devices", [])
    for d in plan["devices"]:
        if d["status"] != "planned":
            continue
        targets = list(d.get("scenes", []))
        for key in ("plant_scene", "payoff_scene", "low_scene",
                    "flip_scene", "want_scene", "need_scene"):
            if key in d:
                targets.append(d[key])
        for idx in targets:
            if 1 <= idx <= len(scenes):
                tag = d["id"]
                if key_is_payoff(d, idx):
                    tag = f"{d['id']}:payoff"
                elif idx == d.get("plant_scene"):
                    tag = f"{d['id']}:plant"
                if tag not in scenes[idx - 1]["storytelling_devices"]:
                    scenes[idx - 1]["storytelling_devices"].append(tag)
    return scenes


def key_is_payoff(device: Dict[str, Any], scene_idx: int) -> bool:
    return scene_idx == device.get("payoff_scene") or \
        scene_idx == device.get("flip_scene") or \
        scene_idx == device.get("need_scene")


# ---------------------------------------------------------------------------
# Script writer: offline narration built ON the device map.
#
# Honest limit: this is a deterministic beat writer, not an LLM. It fills
# the format skeleton (BORE + 4S + Open-Close Loop) and the planned device
# placements with real narration lines - scene by scene, no topic phrase
# stuffed into template lines. Story specifics are extracted from the
# topic (antagonist, prize, time span); where the topic gives nothing, it
# falls back to a generic rise-and-return arc. A human/LLM pass still
# beats it on voice; what it guarantees is structure: hook, loops, plant
# paired with payoff, status flip, end strong.
# ---------------------------------------------------------------------------
WORDS_PER_MINUTE = 140


def _topic_slots(topic: str) -> Dict[str, str]:
    t = topic.lower()
    years = re.search(r"(\d+)\s*years?", t)
    return {
        "years": years.group(1) if years else "10",
        "antagonist": "boss" if "boss" in t else
                      "father-in-law" if "father" in t else "man who wronged you",
        "prize": "company" if "company" in t else
                 "house" if "house" in t else "empire",
        "fired": "yes" if "fired" in t else "",
    }


def _beat_bank(s: Dict[str, str]) -> List[Tuple[str, List[str]]]:
    """Ordered beats: (device id or segment job, narration sentences)."""
    y, boss, prize = s["years"], s["antagonist"], s["prize"]
    return [
        ("cold_open", [
            f"Your {boss} fired you in front of everyone, and not one person in that room said a word.",
            "He slid a cardboard box across the desk and told you to pack your things like you were already forgotten.",
            "You remember the sound of the tape tearing more than his voice.",
            "But what nobody in that room knew was that the box would come back.",
        ]),
        ("status_shift:low", [
            "You carried that cardboard box past forty desks, and every eye dropped to the floor.",
            "The guard who used to salute you held the door like you were a stranger.",
            "Outside, the city kept moving, but your whole life had just been reduced to what fit in one box.",
            "That night you sat with it unopened, asking the only question that mattered: why you?",
        ]),
        ("plant_payoff:plant", [
            "Inside the box, under your old ID card, sat the small brass key to your desk drawer.",
            "You almost threw it away, then slipped it into your pocket instead.",
            "Little did he know, that brass key was the first thing you ever owned that he could not take back.",
            "You kept the cardboard box under your bed, not as a wound, but as a promise.",
        ]),
        ("open_loop", [
            "So how does a man with no job, no savings, and no name buy back the very place that threw him out?",
            "The answer starts in a one-room flat, with a secondhand laptop and a notebook full of names.",
            "Every client your boss had ignored, you wrote down.",
            "Every promise he had broken, you remembered, because broken promises are where money hides.",
        ]),
        ("red_thread", [
            "The cardboard box stayed under the bed through every small win.",
            "First client, first payment, first month you did not borrow from anyone.",
            "You told no one, because silence is the only armour a poor man can afford.",
            "And every night, before sleep, you looked at that box and remembered the tape tearing.",
        ]),
        ("parallel_storytelling", [
            f"Meanwhile, back at the {prize}, your {boss} was celebrating like he had cut dead weight.",
            "He hired louder men, cheaper men, men who nodded faster than they thought.",
            "The clients you used to save at midnight started leaving in daylight.",
            "He called it bad luck, because powerful men never call it a pattern.",
        ]),
        ("foreshadowing", [
            "Years later, people would say the fall began the day he fired you.",
            "At the time, nobody saw it, least of all him.",
            "You saw only your own road, one invoice, one favour, one sleepless night at a time.",
            "What you wanted was revenge, but what you needed was a name nobody could fire.",
        ]),
        ("visual_metaphor", [
            "Your life felt like that cardboard box, light enough for anyone to kick aside.",
            "So you filled it slowly, skill by skill, until it was too heavy to move.",
            "A closed door had thrown you out, so you started building your own building.",
            "The box stayed, but it stopped looking like garbage and started looking like a foundation.",
        ]),
        ("open_loop", [
            "But building quietly is easy to say and brutal to live, so where did it almost break you?",
            "In year three, a partner ran with your money and your best client in the same week.",
            "You sat on the floor beside that cardboard box and laughed, because crying would have cost a day.",
            "Then you opened the notebook again, and started from the page nobody else would read.",
        ]),
        ("midpoint_reversal", [
            "But then everything changed with one phone call you were never supposed to receive.",
            f"The {prize} was bleeding, loans were due, and the bank wanted a buyer before the quarter ended.",
            "The man who fired you was begging strangers for time, and time was not answering.",
            "That is when you understood: he had not thrown you out of the building, he had thrown you out of the fire.",
        ]),
        ("dramatic_irony", [
            "What he didn't know was that the silent buyer circling his debt already had your name on it.",
            "Every loan he signed, you read. Every asset he pledged, you priced.",
            "He thought the market was hunting him, but the market had your face.",
            "You waited, because revenge served early is just anger, and you were done being angry.",
        ]),
        ("ticking_clock", [
            "Then the clock started: thirty days before the bank auctioned everything in public.",
            "Thirty days to raise the money without showing your hand too early.",
            "You sold what you could, borrowed against what you had built, and signed in silence.",
            "On the twenty-ninth day, the brass key in your pocket felt heavier than the cardboard box ever had.",
        ]),
        ("parallel_storytelling", [
            f"Back then, he had forty desks and your whole future in his hands.",
            f"{y} years later, he had one desk, one chair, and a door he was afraid to open.",
            "The same guard still stood outside, older now, saluting whoever owned the building.",
            "He did not know yet whose name that was.",
        ]),
        ("status_shift:flip", [
            f"On the morning the papers closed, you walked in as the owner of the {prize}.",
            "No announcement, no crowd, just your footsteps on a floor that once watched you leave.",
            "Forty desks looked up this time, and nobody dropped their eyes.",
            "Power had not made you loud; it had made you exact.",
        ]),
        ("plant_payoff:payoff", [
            f"Your {boss} stood when you entered, the same man who once slid a box at you like garbage.",
            "You placed the cardboard box on his desk, gently, the way you return something borrowed.",
            "Inside it sat the brass key, and under it, his termination letter, signed by you.",
            "He begged for one more chance, and for a second you heard your own voice from ten years ago.",
        ]),
        ("callback", [
            "You told him to pack his things, and the room went silent the way it had that day.",
            "Then you stopped, because becoming him was never the prize.",
            "You offered him the smallest desk in the building, if he could earn it like everyone else.",
            "The cardboard box stayed on the desk, empty at last, because it had carried you far enough.",
        ]),
        ("cliffhanger", [
            "That evening, the guard saluted you at the door and asked if the box should be thrown away.",
            "You smiled and said no, some things you keep to remember who you refuse to become.",
            f"But as the lift doors closed, one question followed you down: who had really been fired that day?",
        ]),
    ]


def generate_script(topic: str, minutes: float = 5.0,
                    fmt: str = "long") -> Dict[str, Any]:
    """Write a full narration script on the storytelling device map.

    Returns scenes (device-tagged), the joined script text, word count and
    the audit of the result, so the writer's own output is checked by the
    same rules it claims to follow.
    """
    fmt = _fmt(fmt)
    slots = _topic_slots(topic)
    beats = _beat_bank(slots)
    target_words = int(minutes * WORDS_PER_MINUTE)
    if fmt == "shorts":
        beats = [beats[0], beats[2], beats[-3], beats[-1]]
        target_words = min(target_words, 160)

    # Keep the structural beats (hook, plant, flip, payoff, callback, end)
    # always; fill the middle until the target length is reached.
    mandatory = {0, 1, 2, len(beats) - 4, len(beats) - 3,
                 len(beats) - 2, len(beats) - 1}
    beat_words = [len(" ".join(s).split()) for _, s in beats]
    words = sum(beat_words[i] for i in mandatory)
    chosen: List[int] = []
    for i in range(len(beats)):
        if i in mandatory:
            chosen.append(i)
        elif words + beat_words[i] <= target_words:
            chosen.append(i)
            words += beat_words[i]
    scenes: List[Dict[str, Any]] = []
    for i in chosen:
        device, sentences = beats[i]
        text = " ".join(sentences)
        scenes.append({"scene": len(scenes) + 1, "device": device,
                       "sentences": sentences, "text": text,
                       "words": len(text.split())})
    script_text = "\n".join(s["text"] for s in scenes)
    return {
        "topic": topic,
        "video_format": fmt,
        "target_minutes": minutes,
        "word_count": len(script_text.split()),
        "estimated_minutes": round(len(script_text.split()) / WORDS_PER_MINUTE, 1),
        "scene_count": len(scenes),
        "scenes": scenes,
        "script_text": script_text,
        "plan": plan_storytelling(topic, len(scenes), fmt, script_text),
        "audit": audit_script(script_text, fmt, scene_count=len(scenes),
                              topic=topic),
        "writer_note": ("Deterministic offline beat writer on the device "
                        "map; structure is guaranteed, voice still benefits "
                        "from a human/LLM pass."
                        + (" Beat bank exhausted before target length; "
                           "extend middle beats for longer videos."
                           if len(script_text.split()) < target_words * 0.85
                           else "")),
    }
