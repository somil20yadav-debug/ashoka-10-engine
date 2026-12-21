"""Production pack: scene format, style lock, two-image motion, hook scoring,
series planning, title/thumbnail pack, and the one-pack handoff format.

Lock honoured here: NO video clips. Motion comes from still images only —
camera movement by default, and where action is needed, two images of the
same scene (before/after state) so the change reads as motion. Every scene
prompt repeats the style lock so the character stays identical.

The pack is directly importable by Matchsticks: top-level
``format="matchsticks-pack"`` / ``version=1`` with ``title``, ``tags``,
``thumbnail_ideas``, ``style`` and scenes carrying ``text`` / ``duration`` /
``camera`` / ``mood``. The richer A10 fields (``schema_version``,
``video_format``, ``caption``, ``seconds``, ``camera_movement``,
``packaging``, ``series``) are kept alongside for backward compatibility,
so older A10 consumers keep working and no adapter step is needed.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

SCENE_FORMAT_VERSION = "1.0"
PACK_SCHEMA_VERSION = "2.0"
MATCHSTICKS_PACK_FORMAT = "matchsticks-pack"
MATCHSTICKS_PACK_VERSION = 1
CAMERA_MOVES = ["slow zoom in", "slow zoom out", "pan left", "pan right", "static hold", "push-in on face"]
# Matchsticks renderer camera names for the same moves.
MATCHSTICKS_CAMERAS = {
    "slow zoom in": "slow-zoom-in",
    "slow zoom out": "slow-zoom-out",
    "pan left": "pan",
    "pan right": "pan",
    "static hold": "slow-zoom-in",
    "push-in on face": "slow-zoom-in",
}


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


# --------------------------------------------------------------------------
# Visual prompt building: a caption is narration, not a picture. Translate it
# into setting + character action + emotion + camera shot instead of copying
# the caption into the image prompt.
# --------------------------------------------------------------------------
_SETTINGS: List[Tuple[str, str]] = [
    (r"\bparking\b", "an office parking floor with rows of parked cars and concrete pillars"),
    (r"\boffice\b|\bmeeting\b|\bcabin\b|\bdesk\b", "a modern office interior with desks, glass partitions and overhead lights"),
    (r"\bcar\b|\bsuv\b|\bvehicle\b", "beside a small old hatchback car on a city street"),
    (r"\bbuilding\b|\brent\b|\blandlord\b", "in front of a tall office building entrance, looking up at its facade"),
    (r"\bhome\b|\bhouse\b|\bkitchen\b|\bfamily\b|\bfather\b|\bmother\b", "a modest home interior with warm window light"),
    (r"\bschool\b|\bcollege\b|\bclassroom\b|\bexam\b", "a school corridor and classroom doorway"),
    (r"\bvillage\b|\bfarm\b|\bfield\b", "a village lane with fields and low houses behind"),
    (r"\bcity\b|\bstreet\b|\broad\b|\btraffic\b", "a busy city street with shops and passing traffic"),
    (r"\bhospital\b|\bdoctor\b", "a hospital corridor with waiting chairs"),
    (r"\bship\b|\bsea\b|\bocean\b|\bboat\b", "on a ship deck with open sea behind"),
    (r"\bforest\b|\bjungle\b|\btree\b", "a dense forest clearing with tall trees"),
    (r"\bpalace\b|\bking\b|\bqueen\b|\bempire\b|\bwar\b|\bbattle\b", "a historic palace courtyard with stone arches"),
    (r"\bnight\b|\bmidnight\b|\bdark\b", "the same place at night under a single warm light source"),
    (r"\brain\b|\bstorm\b", "the same place in heavy rain with wet reflective ground"),
]
_EMOTIONS: List[Tuple[str, str, str]] = [  # pattern, emotion, mood tag
    (r"\blaugh|\bmock|\binsult|\bhumi|\bpoint", "quiet humiliation, eyes lowered while others laugh", "tension"),
    (r"\bangry|\bshout|\bthrows?\b|\bfurious", "controlled anger, narrowed eyes and clenched jaw", "tension"),
    (r"\bshock|\bsurpris|\bnever expected|\bstunned", "wide-eyed shock, frozen mid-reaction", "tension"),
    (r"\bsad|\bcry|\btears?\b|\balone\b|\binvisible\b", "sad, tired eyes looking down", "calm"),
    (r"\bscared|\bfear|\bafraid|\bwhisper", "fear held back, glancing sideways", "mystery"),
    (r"\bproud|\bowns?\b|\bwon\b|\bsuccess|\bcalm", "calm side-glance confidence", "mystery"),
    (r"\bsecret|\bnobody knows|\bhidden|\bnever told", "guarded expression, hiding what he knows", "mystery"),
]
_ACTIONS: List[Tuple[str, str]] = [
    (r"\blaugh|\bmock", "the boss figure laughs and points while colleagues smirk behind him; the hero stands still beside his old car, saying nothing"),
    (r"\bowns?\b|\blandlord\b|\brent\b", "the hero holds a brass key and property papers, standing calmly while the other man stares in disbelief"),
    (r"\bsign|\bpapers?\b|\bnotice\b|\bletter\b", "hands exchange an important paper across a desk, both faces tense"),
    (r"\bcall|\bphone\b", "the hero speaks on a phone by a window, city lights behind him"),
    (r"\bwalk|\barriv|\benter", "the hero walks in carrying a tiffin box while others turn to look"),
    (r"\bsit|\bwait|\balone\b", "the hero sits alone, head lowered, the space around him empty"),
    (r"\bpoint|\bmeeting\b", "one man stands and points accusingly across a long table; the hero sits at the far end"),
]
_SHOTS = ["wide establishing shot, hero large in the foreground",
          "medium shot at eye level, hero off-centre with negative space",
          "close-up on the hero's face, background softly out of focus",
          "over-the-shoulder shot toward the other character",
          "low-angle shot making the building and hero feel monumental",
          "medium two-shot, both characters clearly readable at phone size"]


def visual_prompt(caption: str, topic: str, style: Dict[str, Any],
                  scene_index: int = 0, aspect: str = "16:9") -> Dict[str, str]:
    """Build a real image prompt from a narration line.

    Returns the prompt plus the parts it was built from. The caption text is
    deliberately NOT copied into the prompt: image models need a picture
    (setting, action, emotion, shot), not a sentence of narration.
    """
    text = (caption or "").lower()
    setting = next((s for pat, s in _SETTINGS if re.search(pat, text)),
                   "a clearly readable everyday location that fits the story beat")
    emotion, mood = "readable, story-true expression", "neutral"
    for pat, emo, md in _EMOTIONS:
        if re.search(pat, text):
            emotion, mood = emo, md
            break
    action = next((a for pat, a in _ACTIONS if re.search(pat, text)),
                  "the hero is caught mid-action in the key beat of this moment, "
                  "body language telling the story without any words")
    shot = _SHOTS[scene_index % len(_SHOTS)]
    prompt = (
        f"{aspect} cinematic illustration. {style['lock_text']}. "
        f"Setting: {setting}. Action: {action}. "
        f"Emotion: {emotion}. Camera: {shot}. "
        "Strong silhouette, one clear focal point, readable as a small phone thumbnail. "
        "No text, no letters, no watermark in the image."
    )
    return {"prompt": prompt, "setting": setting, "action": action,
            "emotion": emotion, "camera_shot": shot, "mood": mood}


def build_scenes(
    topic: str,
    script_text: Optional[str] = None,
    fmt: str = "long",
    style: Optional[Dict[str, Any]] = None,
    motion_scenes: Optional[List[int]] = None,
) -> List[Dict[str, Any]]:
    """Versioned scene list: caption, camera move, seconds, image prompt(s).

    Each scene also carries the Matchsticks field names (``text``,
    ``duration``, ``camera``, ``mood``) so the pack imports directly.
    """
    style = style or style_lock()
    fmt = "shorts" if str(fmt).lower().startswith("short") else "long"
    aspect = "9:16" if fmt == "shorts" else "16:9"
    lines = _split_lines(script_text, topic)
    motion = set(motion_scenes if motion_scenes is not None else [0, len(lines) - 1])
    scenes = []
    for i, line in enumerate(lines):
        words = max(1, len(line.split()))
        seconds = round(min(7.5, max(2.0, words / 2.4)), 1) if fmt == "long" else round(min(4.0, max(1.5, words / 2.8)), 1)
        camera = CAMERA_MOVES[i % len(CAMERA_MOVES)]
        visual = visual_prompt(line, topic, style, i, aspect)
        scene: Dict[str, Any] = {
            "scene": i + 1,
            "caption": line,
            "text": line,
            "camera_movement": camera,
            "camera": MATCHSTICKS_CAMERAS[camera],
            "seconds": seconds,
            "duration": seconds,
            "aspect": aspect,
            "image_prompt": visual["prompt"],
            "visual": {k: visual[k] for k in ("setting", "action", "emotion", "camera_shot")},
            "mood": visual["mood"],
            "motion": "camera_only",
        }
        if i in motion:
            scene["motion"] = "two_image"
            scene["image_prompt_before"] = visual["prompt"] + " State BEFORE the action begins."
            scene["image_prompt_after"] = (
                visual["prompt"] + " State AFTER the action completes. "
                "Identical character, identical place, identical framing as the before image; only the action changed."
            )
            scene["motion_note"] = "Crossfade/morph before->after over ~2s in the editor; no video clip needed."
        scenes.append(scene)
    return scenes


# --------------------------------------------------------------------------
# Hook scoring: honest heuristic. Features that actually carry a POV-story
# opening (second person, concrete stake, reversal) count; vague or bloated
# lines lose points. The score is capped below 100 on purpose: no rule of
# thumb earns a perfect score, and inflating it would be lying.
# --------------------------------------------------------------------------
_STAKE_WORDS = r"\b(own|owns|owned|rent|boss|fired|job|money|rich|poor|debt|salary|house|building|car|landlord|secret|hidden|truth|caught|exposed|revenge|betray\w*|cheat\w*|stole|stolen|dead|died|killed|vanished|missing)\b"
_REVERSAL = r"\b(but|nobody knew|didn'?t know|doesn'?t know|actually|turns out|until|then one day|what (he|she|they) (didn'?t|doesn'?t) know)\b"


def score_hook(hook_text: str, fmt: str = "long") -> Dict[str, Any]:
    """Heuristic hook score (labelled as such), calibrated for POV stories."""
    text = (hook_text or "").strip()
    words = text.split()
    score, reasons = 30, []
    if 4 <= len(words) <= 14:
        score += 15; reasons.append("short enough to land fast")
    elif len(words) > 20:
        score -= 15; reasons.append("too long for an opening line")
    if re.search(r"\b(you|your|pov)\b", text, re.I):
        score += 12; reasons.append("second person: viewer is inside the story")
    if re.search(_STAKE_WORDS, text, re.I):
        score += 12; reasons.append("concrete stake (money, job, secret, loss)")
    reversal = bool(re.search(_REVERSAL, text, re.I))
    if reversal:
        score += 12; reasons.append("reversal promised: what they did not know")
    if re.search(r"\d", text):
        score += 8; reasons.append("concrete number")
    if "?" in text:
        score += 6; reasons.append("open question")
    if not reversal and re.search(r"\b(secret|never|nobody|wrong|hidden|why|how|stop|wait|every morning|every day)\b", text, re.I):
        # elif: a reversal already counted the curiosity, do not double-pay it.
        score += 6; reasons.append("curiosity / repeated-humiliation setup")
    if re.search(r"\b(this is|today we|in this video|let'?s talk|introduction)\b", text, re.I):
        score -= 15; reasons.append("meta intro, no story yet")
    if fmt == "shorts" and len(words) > 12:
        score -= 10; reasons.append("shorts hook must be under ~12 words")
    return {"hook": text, "format": fmt, "score": max(0, min(95, score)),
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


def _title_candidates(topic: str) -> List[str]:
    """POV-story pattern first: humiliation/setup clause + reversal clause."""
    clean = re.sub(r"^\s*pov\s*:\s*", "", topic.strip(), flags=re.I)
    clauses = [c.strip(" .") for c in re.split(r"\s+[—–-]\s+", clean) if c.strip()]
    titles: List[str] = []
    if len(clauses) >= 2:
        setup, reversal = clauses[0], clauses[-1]
        titles.append(f"POV: {setup} — {reversal}")
        titles.append(f"{setup}. {reversal}.")
        # "Your boss mocks..." -> "He mocked... " is too fragile to guess;
        # the nobody-knew frame keeps the reversal without inventing facts.
        titles.append(f"Nobody Knew: {reversal}")
        titles.append(f"{reversal} (And {setup[0].lower() + setup[1:] if setup else setup})")
    elif re.search(r"\b(you|your)\b", clean, re.I):
        titles.append(f"POV: {clean}")
        titles.append(f"Nobody Knew the Truth: {clean}")
        titles.append(f"{clean} — Then Everything Changed")
    else:
        short = " ".join(clean.split()[:8])
        titles.append(f"What Nobody Noticed About {short}")
        titles.append(f"Why {short} Changed Everything")
        titles.append(f"The Untold Story of {short}")
    # De-duplicate, keep order, cap at a length a phone can show.
    seen, out = set(), []
    for t in titles:
        t = re.sub(r"\s+", " ", t).strip()
        if t.lower() not in seen:
            seen.add(t.lower()); out.append(t)
    return out[:4]


def title_thumbnail_pack(topic: str, style: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    style = style or style_lock()
    titles = []
    for t in _title_candidates(topic):
        titles.append({"title": t, "hook_score": score_hook(t)["score"],
                       "mobile_check": _mobile_check(t, 14)})
    # Candidate order is the ranking (POV pattern first); scores are shown
    # for honesty, not used to bury the creator's own title under a formula.
    thumbs = [
        f"{style['lock_text']}. One shocked character, huge empty space for 3 words, topic: {topic}. No text in image.",
        f"{style['lock_text']}. Before/after split frame about {topic}, high contrast. No text in image.",
        f"{style['lock_text']}. Single object close-up linked to {topic}, dark background, one bright accent. No text in image.",
    ]
    return {
        "titles": titles,
        "thumbnails": [{"prompt": p, "overlay_words_max": 3,
                        "mobile_check": _mobile_check(" ".join(topic.split()[:3]), 3)} for p in thumbs],
        # The thumbnail is generated separately, never cut from a video frame.
        "thumbnail_spec": {
            "source": "generate_separately",
            "never_from_video_frame": True,
            "file": "exports/thumbnail.jpg",
            "size": "1280x720",
            "prompt": thumbs[0],
            "overlay_words_max": 3,
        },
    }


def build_production_pack(
    topic: str,
    script_text: Optional[str] = None,
    fmt: str = "long",
    niche: str = "history",
    style: Optional[Dict[str, Any]] = None,
    series_parts: int = 4,
) -> Dict[str, Any]:
    """The one pack a downstream tool (Matchsticks) picks up directly.

    Top level is a valid Matchsticks pack (format/version/title/tags/
    thumbnail_ideas/style/scenes); the A10 schema 2.0 fields ride along
    for backward compatibility. No adapter step between the two tools.
    """
    style = style or style_lock()
    video_format = "shorts" if str(fmt).lower().startswith("short") else "long"
    scenes = build_scenes(topic, script_text, fmt, style)
    hook_line = scenes[0]["caption"] if scenes else topic
    packaging = title_thumbnail_pack(topic, style)
    best_title = packaging["titles"][0]["title"] if packaging["titles"] else topic
    return {
        # Matchsticks pack contract (imported as-is by Matchsticks).
        "format": MATCHSTICKS_PACK_FORMAT,
        "version": MATCHSTICKS_PACK_VERSION,
        "source": "ashoka-10",
        "title": best_title,
        "tags": [niche, "animated story", "pov story"] if niche == "stickman"
                else [niche, "documentary", "mystery"],
        "thumbnail_ideas": [t["prompt"] for t in packaging["thumbnails"]],
        "thumbnail_spec": packaging["thumbnail_spec"],
        "style": {"font": "anton", "caption_style": "minimal", "camera": "slow-zoom-in"},
        # A10 schema 2.0 fields (backward compatible).
        "schema_version": PACK_SCHEMA_VERSION,
        "scene_format_version": SCENE_FORMAT_VERSION,
        "source_engine": "ashoka-10",
        "topic": topic,
        "niche": niche,
        "video_format": video_format,
        "style_lock": style,
        "hook_score": score_hook(hook_line, fmt),
        "scenes": scenes,
        "series": plan_series(topic, series_parts),
        "packaging": packaging,
        "motion_policy": "still images only; camera movement + two-image before/after; no video clips",
        "total_seconds_estimate": round(sum(s["seconds"] for s in scenes), 1),
    }
