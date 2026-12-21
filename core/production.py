"""Production pack: scene format, style lock, two-image motion, hook scoring,
series planning, title/thumbnail pack, and the one-pack handoff format.

Lock honoured here: NO video clips. Motion comes from still images only —
camera movement by default, and where action is needed, two images of the
same scene (before/after state) so the change reads as motion. Every scene
prompt repeats the style lock so the character stays identical.
"""

import re
from typing import Any, Dict, List, Optional

SCENE_FORMAT_VERSION = "1.0"
PACK_SCHEMA_VERSION = "2.0"
CAMERA_MOVES = ["slow zoom in", "slow zoom out", "pan left", "pan right", "static hold", "push-in on face"]


def style_lock(reference_image: str = "", description: str = "", character_sheet: str = "") -> Dict[str, Any]:
    """One style description repeated verbatim in every scene prompt."""
    parts = [p.strip() for p in (character_sheet, description) if p and p.strip()]
    lock_text = "; ".join(parts) if parts else "consistent character design, same art style in every scene"
    return {
        "reference_image": reference_image or None,
        "character_sheet": character_sheet or None,
        "description": description or None,
        "lock_text": lock_text,
        "rule": "Same character, same place, same art style in every image; only the action changes.",
    }


def _split_lines(script_text: Optional[str], topic: str) -> List[str]:
    if script_text:
        lines = [ln.strip() for ln in re.split(r"(?<=[.!?])\s+|\n+", script_text) if ln.strip()]
        if lines:
            return lines
    return [
        f"Hook: the one detail about {topic} nobody talks about.",
        f"Setup: what everyone believes about {topic}.",
        f"Turn: the evidence that breaks that belief.",
        f"Payoff: what it actually means, and what happens next.",
    ]


def build_scenes(
    topic: str,
    script_text: Optional[str] = None,
    fmt: str = "long",
    style: Optional[Dict[str, Any]] = None,
    motion_scenes: Optional[List[int]] = None,
) -> List[Dict[str, Any]]:
    """Versioned scene list: caption, camera move, seconds, image prompt(s)."""
    style = style or style_lock()
    fmt = "shorts" if str(fmt).lower().startswith("short") else "long"
    lines = _split_lines(script_text, topic)
    motion = set(motion_scenes if motion_scenes is not None else [0, len(lines) - 1])
    scenes = []
    for i, line in enumerate(lines):
        words = max(1, len(line.split()))
        seconds = round(min(7.5, max(2.0, words / 2.4)), 1) if fmt == "long" else round(min(4.0, max(1.5, words / 2.8)), 1)
        camera = CAMERA_MOVES[i % len(CAMERA_MOVES)]
        base_prompt = f"{style['lock_text']}. Scene: {line} Topic: {topic}. No text in image."
        scene: Dict[str, Any] = {
            "scene": i + 1,
            "caption": line,
            "camera_movement": camera,
            "seconds": seconds,
            "aspect": "9:16" if fmt == "shorts" else "16:9",
            "image_prompt": base_prompt,
            "motion": "camera_only",
        }
        if i in motion:
            scene["motion"] = "two_image"
            scene["image_prompt_before"] = base_prompt + " State BEFORE the action begins."
            scene["image_prompt_after"] = (
                base_prompt + " State AFTER the action completes. "
                "Identical character, identical place, identical framing as the before image; only the action changed."
            )
            scene["motion_note"] = "Crossfade/morph before->after over ~2s in the editor; no video clip needed."
        scenes.append(scene)
    return scenes


def score_hook(hook_text: str, fmt: str = "long") -> Dict[str, Any]:
    """Heuristic hook score (labelled as such): length, number, question, curiosity words."""
    text = (hook_text or "").strip()
    words = text.split()
    score, reasons = 40, []
    if 4 <= len(words) <= 14:
        score += 20; reasons.append("short enough to land fast")
    elif len(words) > 20:
        score -= 15; reasons.append("too long for an opening line")
    if re.search(r"\d", text):
        score += 15; reasons.append("concrete number")
    if "?" in text:
        score += 10; reasons.append("open question")
    if re.search(r"\b(secret|never|nobody|wrong|actually|hidden|truth|why|how|stop|wait)\b", text, re.I):
        score += 15; reasons.append("curiosity word")
    if fmt == "shorts" and len(words) > 12:
        score -= 10; reasons.append("shorts hook must be under ~12 words")
    return {"hook": text, "format": fmt, "score": max(0, min(100, score)),
            "reasons": reasons, "note": "Heuristic rule of thumb, not a measured CTR prediction."}


def plan_series(topic: str, parts: int = 4) -> Dict[str, Any]:
    parts = max(3, min(5, int(parts)))
    beats = [
        ("The Hook", "open the biggest question, answer nothing yet"),
        ("The Setup", "what everyone believes, and why it is incomplete"),
        ("The Turn", "the evidence that changes the story"),
        ("The Cost", "what was lost / what it changed"),
        ("The Payoff", "full answer plus the next series tease"),
    ][:parts] if parts == 5 else [
        ("The Hook", "open the biggest question, answer nothing yet"),
        ("The Turn", "the evidence that changes the story"),
        ("The Cost", "what was lost / what it changed"),
        ("The Payoff", "full answer plus the next series tease"),
    ][:parts]
    return {
        "topic": topic,
        "parts": [
            {"part": i + 1, "title": f"{topic} — Part {i + 1}: {name}",
             "hook": f"Part {i + 1} of {topic}: {name.lower()} — {job}.",
             "ending": "End on the unanswered question for the next part." if i < parts - 1 else "Close the loop, tease the next topic."}
            for i, (name, job) in enumerate(beats)
        ],
    }


def _mobile_check(text: str, max_words: int) -> Dict[str, Any]:
    words = text.split()
    return {"words": len(words), "readable_on_mobile": len(words) <= max_words,
            "note": "Keep it short and large; phone viewers decide in ~2 seconds."}


def title_thumbnail_pack(topic: str, style: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    style = style or style_lock()
    titles = [
        f"The Untold Turning Point of {topic}",
        f"What Nobody Noticed About {topic}",
        f"Why {topic} Changed Everything",
    ]
    thumbs = [
        f"{style['lock_text']}. One shocked character, huge empty space for 3 words, topic: {topic}. No text in image.",
        f"{style['lock_text']}. Before/after split frame about {topic}, high contrast. No text in image.",
        f"{style['lock_text']}. Single object close-up linked to {topic}, dark background, one bright accent. No text in image.",
    ]
    return {
        "titles": [{"title": t, "mobile_check": _mobile_check(t, 9)} for t in titles],
        "thumbnails": [{"prompt": p, "overlay_words_max": 3,
                        "mobile_check": _mobile_check(" ".join(topic.split()[:3]), 3)} for p in thumbs],
    }


def build_production_pack(
    topic: str,
    script_text: Optional[str] = None,
    fmt: str = "long",
    niche: str = "history",
    style: Optional[Dict[str, Any]] = None,
    series_parts: int = 4,
) -> Dict[str, Any]:
    """The one pack a downstream tool (e.g. Matchsticks) can pick up directly."""
    style = style or style_lock()
    scenes = build_scenes(topic, script_text, fmt, style)
    hook_line = scenes[0]["caption"] if scenes else topic
    return {
        "schema_version": PACK_SCHEMA_VERSION,
        "scene_format_version": SCENE_FORMAT_VERSION,
        "source_engine": "ashoka-10",
        "topic": topic,
        "niche": niche,
        "format": "shorts" if str(fmt).lower().startswith("short") else "long",
        "style_lock": style,
        "hook_score": score_hook(hook_line, fmt),
        "scenes": scenes,
        "series": plan_series(topic, series_parts),
        "packaging": title_thumbnail_pack(topic, style),
        "motion_policy": "still images only; camera movement + two-image before/after; no video clips",
        "total_seconds_estimate": round(sum(s["seconds"] for s in scenes), 1),
    }
