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
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.storytelling import (annotate_scenes, generate_script,
                               storytelling_for_pack)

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
# Scene grouping: a script sentence is not a scene. A ~13-minute script has
# ~199 sentences but only ~47 main scenes worth generating images for, so
# consecutive sentences are grouped into main scenes balanced by word count
# (roughly equal narration time each). Every sentence survives exactly once,
# in order, inside its scene's caption/text and ``sentences`` list.
# --------------------------------------------------------------------------
WORDS_PER_SCENE = {"long": 40, "shorts": 14}  # ~16s / ~5s of narration


def default_target_scenes(lines: List[str], fmt: str = "long") -> int:
    """Sensible main-scene count for a script of this length.

    Long form: ~40 words per scene, so a 199-sentence / ~1,900-word script
    lands near 47 scenes instead of 199. Short scripts keep one scene per
    line; the count never exceeds the number of lines available.
    """
    fmt = "shorts" if str(fmt).lower().startswith("short") else "long"
    total_words = sum(len(ln.split()) for ln in lines)
    target = round(total_words / WORDS_PER_SCENE[fmt])
    floor = 4 if fmt == "long" else 3
    ceiling = 60 if fmt == "long" else 20
    return max(1, min(len(lines), max(floor, min(ceiling, target))))


def group_lines_into_scenes(lines: List[str], target_scenes: int) -> List[List[str]]:
    """Split ordered lines into ``target_scenes`` word-balanced groups."""
    if not lines:
        return []
    target = max(1, min(int(target_scenes), len(lines)))
    if target == len(lines):
        return [[ln] for ln in lines]
    total_words = sum(len(ln.split()) for ln in lines)
    groups: List[List[str]] = []
    current: List[str] = []
    current_words = 0
    words_done = 0
    for i, line in enumerate(lines):
        current.append(line)
        current_words += len(line.split())
        lines_left = len(lines) - i - 1
        groups_left_after = target - len(groups) - 1
        # Close the group once it reaches its fair share of the remaining
        # words, but always leave at least one line per remaining group.
        ideal = (total_words - words_done) / max(1, (groups_left_after + 1))
        must_close = lines_left == groups_left_after  # one line per group left
        if groups_left_after > 0 and lines_left >= groups_left_after and (
                current_words >= ideal or must_close):
            groups.append(current)
            words_done += current_words
            current, current_words = [], 0
    if current:
        groups.append(current)
    return groups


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
    (r"\bmountain\b|\bsnow\b|\bpass\b|\btent\b", "a snowy mountain pass at dusk, one torn tent in the wind"),
    (r"\bisland\b", "a rocky island shore with rough sea behind"),
    (r"\bprison\b|\bjail\b|\bcell\b", "a bare prison cell with one shaft of light"),
    (r"\bwedding\b|\bmarriage\b|\bwife\b|\bhusband\b", "a wedding hall with garlands and rows of chairs, one side empty"),
    (r"\bdesert\b|\bstairs\b|\bstaircase\b", "a desert plain with stone stairs descending into darkness"),
]
_EMOTIONS: List[Tuple[str, str, str]] = [  # pattern, emotion, mood tag
    (r"\blaugh|\bmock|\binsult|\bhumi|\bpoint", "quiet humiliation, eyes lowered while others laugh", "tension"),
    (r"\bangry|\bshout|\bthrows?\b|\bfurious", "controlled anger, narrowed eyes and clenched jaw", "tension"),
    (r"\bshock|\bsurpris|\bnever expected|\bstunned", "wide-eyed shock, frozen mid-reaction", "tension"),
    (r"\bsad|\bcry|\btears?\b|\balone\b|\binvisible\b", "sad, tired eyes looking down", "calm"),
    (r"\bscared|\bfear|\bafraid|\bwhisper|\bmissing\b|\bvanish|\bincident\b|\bdead\b", "fear held back, glancing sideways", "mystery"),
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
    target_scenes: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Versioned main-scene list: caption, camera move, seconds, image prompt(s).

    Script sentences are grouped into main scenes (see
    ``group_lines_into_scenes``): ``target_scenes`` sets the count
    explicitly, otherwise a length-based default applies (~47 scenes for a
    199-sentence long script, one scene per line for a short script).
    Each scene also carries the Matchsticks field names (``text``,
    ``duration``, ``camera``, ``mood``) so the pack imports directly.
    """
    style = style or style_lock()
    fmt = "shorts" if str(fmt).lower().startswith("short") else "long"
    aspect = "9:16" if fmt == "shorts" else "16:9"
    lines = _split_lines(script_text, topic)
    target = target_scenes if target_scenes is not None else default_target_scenes(lines, fmt)
    groups = group_lines_into_scenes(lines, target)
    motion = set(motion_scenes if motion_scenes is not None else [0, len(groups) - 1])
    scenes = []
    for i, group in enumerate(groups):
        line = " ".join(group)
        words = max(1, len(line.split()))
        # Honest narration time for the whole main scene; no artificial cap
        # that would shrink a 16-second scene to 7.5s in the editor.
        seconds = round(max(2.0, words / 2.4), 1) if fmt == "long" else round(max(1.5, words / 2.8), 1)
        camera = CAMERA_MOVES[i % len(CAMERA_MOVES)]
        visual = visual_prompt(line, topic, style, i, aspect)
        scene: Dict[str, Any] = {
            "scene": i + 1,
            "caption": line,
            "text": line,
            "sentences": list(group),
            "sentence_count": len(group),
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
# opening count, each on its own line so the score can be explained:
# POV pattern, second person, concrete stakes, conflict/humiliation, a
# curiosity gap (what they did not know / already yours), and specific
# numbers or names. Vague or bloated lines lose points. The base is low on
# purpose — a hook earns its score — and the cap stays at 95: no rule of
# thumb earns a perfect score, and inflating it would be lying.
# --------------------------------------------------------------------------
_STAKE_WORDS = (r"\b(own|owns|owned|rent|boss|fired|job|money|rich|poor|debt|"
                r"salary|house|building|car|landlord|company|wife|husband|"
                r"father|mother|family|secret|hidden|truth|caught|exposed|"
                r"revenge|betray\w*|cheat\w*|stole|stolen|dead|died|killed|"
                r"vanished|missing|crore|lakh|million|bankrupt)\b")
_CONFLICT = (r"\b(mock\w*|laugh\w*|insult\w*|humiliat\w*|left|threw|throws?|"
             r"fired|slapped|shout\w*|betray\w*|cheat\w*|stole|kicked|"
             r"rejected|ignored|called (you|him|her)|pointed)\b")
_CURIOSITY_GAP = (r"\b(nobody knew|no one knew|didn'?t know|doesn'?t know|"
                  r"does not know|what (he|she|they) (didn'?t|doesn'?t) know|"
                  r"already (yours|his|hers|owned)|was already|secretly|"
                  r"turns out|until one day|then one day|never told|"
                  r"nobody (was meant|ever)|never (found|read|opened)|"
                  r"hidden truth|the truth is)\b")
_NUMBER_WORDS = (r"\b(one|two|three|four|five|six|seven|eight|nine|ten|"
                 r"eleven|twelve|fifteen|twenty|thirty|forty|fifty|hundred|"
                 r"thousand|first|last)\b")


def _specific_name(text: str) -> bool:
    """A capitalised name mid-hook counts; Title Case Everything does not.

    Sentence-initial words (and the word after 'POV:') are capitalised by
    grammar, not because they are names, so they never count.
    """
    tokens = re.findall(r"[A-Za-z']+|[.!?:]", text)
    words = [t for t in tokens if re.search(r"[A-Za-z]", t)]
    if len(words) < 3:
        return False
    capitalised = [w for w in words if w[:1].isupper()]
    if len(capitalised) / len(words) > 0.7:
        return False  # title case, not a specific name
    common = {"pov", "i", "you", "your", "yours", "nobody", "the", "a", "an",
              "he", "she", "they", "his", "her", "their", "what", "why", "how"}
    sentence_start = True
    for token in tokens:
        if token in ".!?:":
            sentence_start = True
            continue
        if (not sentence_start and token[:1].isupper()
                and token.lower() not in common):
            return True
        sentence_start = False
    return False


def score_hook(hook_text: str, fmt: str = "long") -> Dict[str, Any]:
    """Heuristic hook score (labelled as such), calibrated for POV stories.

    Strong pattern (POV + stakes + conflict + curiosity gap) scores high;
    a vague or meta opening scores low. Capped at 95.
    """
    text = (hook_text or "").strip()
    words = [w for w in text.split() if re.search(r"[A-Za-z0-9]", w)]
    score, reasons = 10, []
    # Length: fast to land, but a full setup+reversal needs room.
    if 5 <= len(words) <= 16:
        score += 10; reasons.append("short enough to land fast")
    elif 17 <= len(words) <= 22:
        score += 4; reasons.append("a little long, still readable")
    elif len(words) > 22:
        score -= 12; reasons.append("too long for an opening line")
    elif words:
        score -= 5; reasons.append("too thin to promise a story")
    # POV pattern is the format's strongest signal, on top of second person.
    if re.match(r"\s*pov\b", text, re.I):
        score += 16; reasons.append("POV pattern: viewer is cast in the story")
    if re.search(r"\b(you|your|yours)\b", text, re.I):
        score += 10; reasons.append("second person: viewer is inside the story")
    stakes = {m.lower() for m in re.findall(_STAKE_WORDS, text, re.I)}
    if stakes:
        score += 14; reasons.append("concrete stake (money, job, family, loss)")
        if len(stakes) >= 3:
            score += 4; reasons.append("several stakes stacked")
    if re.search(_CONFLICT, text, re.I):
        score += 8; reasons.append("conflict or humiliation in the opening beat")
    curiosity = bool(re.search(_CURIOSITY_GAP, text, re.I))
    if curiosity:
        score += 16; reasons.append("curiosity gap: what they did not know")
    elif re.search(r"[—–-].*\b(own|owns|owned|already|secret|truth|actually)\b",
                   text, re.I) or re.search(r"\bbut\b.*\b(own|secret|truth)\b",
                                             text, re.I):
        # Setup clause, dash, reversal clause: the POV title structure.
        score += 8; reasons.append("setup/reversal structure promises a turn")
    elif re.search(r"\b(secret|never|nobody|hidden|why|how|wrong|stop|wait|"
                   r"every morning|every day)\b", text, re.I):
        score += 7; reasons.append("curiosity / repeated-humiliation setup")
    specific_number = bool(re.search(r"\d", text) or re.search(_NUMBER_WORDS, text, re.I))
    if specific_number:
        score += 7; reasons.append("specific number")
    specific_name = _specific_name(text)
    if specific_name:
        score += 6; reasons.append("specific name")
    if "?" in text:
        score += 5; reasons.append("open question")
    if not stakes and not curiosity and not specific_number and not specific_name:
        score -= 10; reasons.append("no stake and no curiosity gap")
    if re.search(r"\b(interesting|amazing|awesome|some|something|things|stuff)\b",
                 text, re.I):
        score -= 8; reasons.append("vague wording, nothing concrete promised")
    if re.search(r"\b(this is|today we|in this video|let'?s talk|introduction|"
                 r"welcome to)\b", text, re.I):
        score -= 18; reasons.append("meta intro, no story yet")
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


# --------------------------------------------------------------------------
# Tags + thumbnail: topic-specific, never generic filler. Tags come from the
# topic's own clauses, key phrases and stake nouns; bare 'documentary' /
# 'mystery' style tags say nothing and are not emitted. The thumbnail prompt
# names the character, the emotion, the setting, the contrast, and the exact
# big 2-3 overlay words — not a template with the topic pasted in.
# --------------------------------------------------------------------------
_TAG_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "at", "to", "for",
    "with", "about", "how", "why", "what", "who", "your", "you", "yours",
    "his", "her", "their", "he", "she", "they", "was", "were", "is", "are",
    "pov", "nobody", "knew", "know", "already",
}
_GENERIC_TAGS = {"documentary", "mystery", "history", "story", "video",
                 "animated", "interesting", "facts"}


def _content_words(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9']+", (text or "").lower())
            if len(w) > 2 and w not in _TAG_STOPWORDS]


def generate_tags(topic: str, niche: str = "history",
                  script_text: Optional[str] = None) -> List[str]:
    """Topic-specific tags from the topic's clauses and key nouns."""
    clean = re.sub(r"^\s*pov\s*:\s*", "", (topic or "").strip(), flags=re.I)
    clauses = [c.strip(" .") for c in re.split(r"\s+[—–-]\s+", clean) if c.strip()]
    tags: List[str] = []

    def add(tag: str) -> None:
        tag = re.sub(r"\s+", " ", tag.lower()).strip(" .")
        if tag and tag not in tags and tag not in _GENERIC_TAGS and len(tag) <= 45:
            tags.append(tag)

    # The topic's own setup and reversal clauses, as searchable phrases.
    for clause in clauses:
        words = clause.split()
        add(" ".join(words[:6]))
        content = _content_words(clause)
        if len(content) >= 2:
            add(" ".join(content[:4]))
    # Stake nouns actually present in the topic (boss, car, building...).
    for noun in sorted({m.lower() for m in re.findall(_STAKE_WORDS, clean, re.I)}):
        add(noun)
    # Script nouns only fill gaps; the topic stays the source of truth.
    if script_text and len(tags) < 6:
        for noun in sorted({m.lower() for m in
                            re.findall(_STAKE_WORDS, script_text, re.I)}):
            add(noun)
    # One qualified format tag, never bare generic filler. Added before the
    # phrase fillers below so the cap cannot cut it off.
    if niche == "stickman":
        add("pov animated story")
        add("stickman story")
    elif niche == "history":
        add("history documentary story")
    elif niche:
        add(f"{niche} story")
    # Key phrases: adjacent content-word pairs inside each clause.
    for clause in clauses:
        content = _content_words(clause)
        for a, b in zip(content, content[1:]):
            add(f"{a} {b}")
    return tags[:12]


def thumbnail_overlay_words(topic: str) -> str:
    """The big 2-3 words on the thumbnail, taken from the reversal itself."""
    text = (topic or "").lower()
    if re.search(r"\b(you|yours)\b.*\b(own|owns|owned)\b|\bown(s|ed)?\b.*\bbuilding\b", text):
        return "YOU OWN IT"
    if re.search(r"\balready yours\b", text):
        return "ALREADY YOURS"
    if re.search(r"\bleft you\b", text):
        return "SHE LEFT YOU" if re.search(r"\bwife\b", text) else "LEFT YOU"
    if re.search(r"\bmock|\blaugh|\binsult", text):
        return "HE MOCKED YOU"
    if re.search(r"\bfired\b", text):
        return "YOU'RE FIRED"
    if re.search(r"\bsecret\b|\bhidden\b|\bnobody knew\b", text):
        return "NOBODY KNEW"
    content = [w for w in _content_words(topic) if w not in _GENERIC_TAGS]
    return " ".join(content[:3]).upper() or "THE TRUTH"


def _thumbnail_prompts(topic: str, style: Dict[str, Any],
                       niche: str) -> Tuple[List[str], Dict[str, Any]]:
    visual = visual_prompt(topic, topic, style, 0, "16:9")
    overlay = thumbnail_overlay_words(topic)
    character = style.get("character_sheet") or style["lock_text"]
    emotion = visual["emotion"]
    setting = visual["setting"]
    contrast = ("bright warm light on the hero against a dark teal-black "
                "background, one saturated red accent")
    base = (
        f"16:9 YouTube thumbnail, generated separately, never a video frame. "
        f"Character: {character}. "
        f"Emotion: {emotion}, face huge and readable at phone size. "
        f"Setting: {setting}. "
        f"Contrast: {contrast}. "
        f"Composition: hero fills the left half, looking toward the right; "
        f"right half kept clean for text. "
        f"Overlay text, exact words only, huge bold condensed capital letters "
        f"with a thick dark outline: \"{overlay}\". No other text, no letters "
        f"anywhere else, no watermark."
    )
    variants = [
        base,
        (f"16:9 YouTube thumbnail, generated separately, never a video frame. "
         f"Character: {character}, shown twice in a before/after split — "
         f"humiliated on the left, calm and in control on the right. "
         f"Emotion: {emotion} turning into quiet confidence. "
         f"Setting: {setting}. Contrast: {contrast}. "
         f"Overlay text, exact words only, huge bold condensed capital "
         f"letters across the bottom: \"{overlay}\". No other text, no watermark."),
        (f"16:9 YouTube thumbnail, generated separately, never a video frame. "
         f"Extreme close-up of the character ({character}) with the key object "
         f"from the story large in the foreground. Emotion: {emotion}. "
         f"Setting: {setting}, background dark and blurred. "
         f"Contrast: {contrast}. "
         f"Overlay text, exact words only, huge bold condensed capital "
         f"letters in the empty upper corner: \"{overlay}\". "
         f"No other text, no watermark."),
    ]
    spec = {
        "source": "generate_separately",
        "never_from_video_frame": True,
        "file": "exports/thumbnail.jpg",
        "size": "1280x720",
        "prompt": variants[0],
        "overlay_text": overlay,
        "overlay_words_max": 3,
        "character": character,
        "emotion": emotion,
        "contrast": contrast,
    }
    return variants, spec


def title_thumbnail_pack(topic: str, style: Optional[Dict[str, Any]] = None,
                         niche: str = "history") -> Dict[str, Any]:
    style = style or style_lock()
    titles = []
    for t in _title_candidates(topic):
        titles.append({"title": t, "hook_score": score_hook(t)["score"],
                       "mobile_check": _mobile_check(t, 14)})
    # Candidate order is the ranking (POV pattern first); scores are shown
    # for honesty, not used to bury the creator's own title under a formula.
    thumbs, thumbnail_spec = _thumbnail_prompts(topic, style, niche)
    overlay = thumbnail_spec["overlay_text"]
    return {
        "titles": titles,
        "tags": generate_tags(topic, niche),
        "thumbnails": [{"prompt": p, "overlay_text": overlay,
                        "overlay_words_max": 3,
                        "mobile_check": _mobile_check(overlay, 3)} for p in thumbs],
        # The thumbnail is generated separately, never cut from a video frame.
        "thumbnail_spec": thumbnail_spec,
    }


def build_production_pack(
    topic: str,
    script_text: Optional[str] = None,
    fmt: str = "long",
    niche: str = "history",
    style: Optional[Dict[str, Any]] = None,
    series_parts: int = 4,
    target_scenes: Optional[int] = None,
    write_script: bool = False,
    minutes: float = 5.0,
    seconds: Optional[float] = None,
    characters: Optional[Sequence[str]] = None,
    mode: str = "narration",
    language: str = "english",
) -> Dict[str, Any]:
    """The one pack a downstream tool (Matchsticks) picks up directly.

    Top level is a valid Matchsticks pack (format/version/title/tags/
    thumbnail_ideas/style/scenes); the A10 schema 2.0 fields ride along
    for backward compatibility. No adapter step between the two tools.
    ``target_scenes`` overrides the length-based main-scene count.
    """
    style = style or style_lock()
    video_format = "shorts" if str(fmt).lower().startswith("short") else "long"
    written = None
    if write_script and not script_text:
        # A10 writes the script itself, from the topic, on the device map.
        written = generate_script(topic, minutes=minutes, fmt=fmt,
                                  seconds=seconds, characters=characters,
                                  mode=mode, language=language)
        script_text = written["script_text"]
    scenes = build_scenes(topic, script_text, fmt, style,
                          target_scenes=target_scenes)
    # The hook is the opening sentence, not the whole first main scene.
    hook_line = (scenes[0]["sentences"][0] if scenes and scenes[0].get("sentences")
                 else scenes[0]["caption"] if scenes else topic)
    packaging = title_thumbnail_pack(topic, style, niche=niche)
    best_title = packaging["titles"][0]["title"] if packaging["titles"] else topic
    # Storytelling layer (v1.4.0): format skeleton + device map before
    # writing, heuristic audit after. Scenes are tagged with the planned
    # devices landing in them; Matchsticks ignores the extra fields.
    storytelling = storytelling_for_pack(topic, scenes, fmt, script_text)
    if written:
        storytelling["written_script"] = {
            k: written[k] for k in ("word_count", "estimated_minutes",
                                    "estimated_seconds", "scene_count",
                                    "characters", "mode", "language",
                                    "writer_note")}
    annotate_scenes(scenes, storytelling["plan"])
    return {
        # Matchsticks pack contract (imported as-is by Matchsticks).
        "format": MATCHSTICKS_PACK_FORMAT,
        "version": MATCHSTICKS_PACK_VERSION,
        "source": "ashoka-10",
        "title": best_title,
        "tags": generate_tags(topic, niche, script_text),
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
        "scene_count": len(scenes),
        "sentence_count": sum(s.get("sentence_count", 1) for s in scenes),
        "target_scenes": target_scenes,
        "scenes": scenes,
        "storytelling": storytelling,
        "series": plan_series(topic, series_parts),
        "packaging": packaging,
        "motion_policy": "still images only; camera movement + two-image before/after; no video clips",
        "total_seconds_estimate": round(sum(s["seconds"] for s in scenes), 1),
    }
