"""Script audit: which devices are actually present in a written script,
where, which are missing, and where a loop breaks. Heuristic over text
cues and structure; see HEURISTIC_NOTE.

Split out of core/storytelling.py; import through core.storytelling.
"""


import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple


from core.storytelling_devices import (CORE_LONG, CORE_SHORT, DEVICES,
                                       _fmt,
                                       DEVICE_BY_ID, HEURISTIC_NOTE,
                                       plan_storytelling)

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
    return [w for w in re.findall(r"[a-z][a-z'-]{2,}", text.lower())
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
                    r"threw|slammed|walked out|in front of|nobody|laughed|"
                    r"alone|never believed)\b)", first, re.I):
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

