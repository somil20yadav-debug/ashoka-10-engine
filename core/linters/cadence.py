"""
The Ashoka-10 Engine (A10) - Retention Cadence & Per-Scene Pacing Analyzer
Rule-of-thumb narration pacing & visual cut-cue analyzer configured via config/settings.yaml.
Supports whole-script analysis (`analyze_script`) and per-scene pacing (`analyze_scenes`)
with over-limit stretches and suggested split points.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from core.config import load_settings

SCENE_HEADER_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?(?:\[?\s*SCENE\s+\d+[^\]\n]*\]?|SCENE\s+\d+\s*[:\-]?.*)\s*$",
    re.IGNORECASE,
)


class RetentionCadenceAnalyzer:
    def __init__(self, avg_wpm: Optional[float] = None, settings: Optional[Dict[str, Any]] = None):
        cfg = (settings or load_settings()).get("cadence", {})
        self.target_wpm_min = int(cfg.get("target_wpm_min", 135))
        self.target_wpm_max = int(cfg.get("target_wpm_max", 155))
        self.avg_wpm = float(avg_wpm if avg_wpm is not None else cfg.get("default_wpm", 145.0))
        if self.avg_wpm <= 0:
            raise ValueError(f"avg_wpm must be positive, got {self.avg_wpm}")
        self.words_per_second = self.avg_wpm / 60.0
        self.max_seconds_without_cut = float(cfg.get("max_seconds_without_cut", 7.5))
        self.max_scene_seconds = float(cfg.get("max_scene_seconds", 15.0))
        self.split_target_seconds = float(cfg.get("split_target_seconds", 6.5))
        ratings_cfg = cfg.get("pacing_ratings", {})
        self.excellent_max_dz = int(ratings_cfg.get("excellent_max_danger_zones", 0))
        self.moderate_max_dz = int(ratings_cfg.get("moderate_max_danger_zones", 3))
        self.heuristic_note = cfg.get(
            "heuristic_note",
            "Rule of thumb for documentary narration pacing; not an empirical guarantee.",
        )

    @staticmethod
    def _split_into_scenes(script_text: str) -> List[Tuple[str, str]]:
        """Splits script into (scene_title, body_text) pairs by explicit headers or blank-line blocks."""
        lines = script_text.strip().splitlines()
        has_headers = any(SCENE_HEADER_RE.match(line) for line in lines)

        if has_headers:
            scenes: List[Tuple[str, List[str]]] = []
            current_title = "Scene 1"
            current_body: List[str] = []
            for line in lines:
                if SCENE_HEADER_RE.match(line):
                    if current_body:
                        scenes.append((current_title, current_body))
                        current_body = []
                    current_title = line.strip().lstrip("#").strip(" []")
                else:
                    if line.strip():
                        current_body.append(line.strip())
            if current_body:
                scenes.append((current_title, current_body))
            return [(t, " ".join(b)) for t, b in scenes if b]

        # Fall back to paragraph blocks separated by blank lines or '---'
        blocks = [b.strip() for b in re.split(r"\n\s*(?:---+\s*\n|\n+)", script_text.strip()) if b.strip()]
        return [(f"Scene {idx}", " ".join(block.splitlines())) for idx, block in enumerate(blocks, start=1)]

    def _suggest_splits_for_text(self, text: str, scene_start_sec: float) -> List[Dict[str, Any]]:
        """Suggests concrete word/clause split points when a stretch exceeds max_seconds_without_cut."""
        target_words = max(4, int(self.split_target_seconds * self.words_per_second))
        # Prefer splitting at punctuation/clause boundaries first
        clauses = [c.strip() for c in re.split(r"(?<=[,;:.!?])\s+", text.strip()) if c.strip()]
        suggestions: List[Dict[str, Any]] = []

        if len(clauses) > 1:
            acc_words = 0
            cum_words = 0
            for idx, clause in enumerate(clauses[:-1]):
                w = len(clause.split())
                acc_words += w
                cum_words += w
                if acc_words >= target_words:
                    suggestions.append({
                        "at_seconds": round(scene_start_sec + (cum_words / self.words_per_second), 1),
                        "after_phrase": clause[-45:] if len(clause) > 45 else clause,
                        "reason": f"Clause boundary near {self.split_target_seconds}s rule-of-thumb target",
                    })
                    acc_words = 0
        if not suggestions:
            words = text.split()
            for idx in range(target_words, len(words), target_words):
                suggestions.append({
                    "at_seconds": round(scene_start_sec + (idx / self.words_per_second), 1),
                    "after_phrase": " ".join(words[max(0, idx - 5):idx]),
                    "reason": f"Word-count split every ~{self.split_target_seconds}s ({target_words} words at {self.avg_wpm} WPM)",
                })
        return suggestions

    def analyze_scenes(self, script_text: str) -> Dict[str, Any]:
        """Produces a per-scene pacing report with over-limit stretches and suggested split points."""
        stripped = (script_text or "").strip()
        if not stripped:
            return {
                "status": "INSUFFICIENT_TEXT",
                "scene_count": 0,
                "over_limit_scene_count": 0,
                "scenes": [],
                "thresholds": {
                    "avg_wpm": self.avg_wpm,
                    "max_seconds_without_cut": self.max_seconds_without_cut,
                    "max_scene_seconds": self.max_scene_seconds,
                    "split_target_seconds": self.split_target_seconds,
                },
                "heuristic_note": self.heuristic_note,
            }

        raw_scenes = self._split_into_scenes(stripped)
        scene_reports: List[Dict[str, Any]] = []
        cursor_sec = 0.0
        over_limit_scenes = 0

        for idx, (title, body) in enumerate(raw_scenes, start=1):
            words = body.split()
            word_count = len(words)
            est_sec = round(word_count / self.words_per_second, 2)
            sentences = [s for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]

            over_limit_stretches: List[Dict[str, Any]] = []
            suggested_splits: List[Dict[str, Any]] = []
            local_cursor = cursor_sec

            for sentence in sentences:
                s_words = len(sentence.split())
                s_sec = round(s_words / self.words_per_second, 2)
                if s_sec > self.max_seconds_without_cut:
                    over_limit_stretches.append({
                        "text": sentence,
                        "duration_seconds": s_sec,
                        "start_seconds": round(local_cursor, 1),
                        "limit_seconds": self.max_seconds_without_cut,
                    })
                    suggested_splits.extend(self._suggest_splits_for_text(sentence, local_cursor))
                local_cursor += s_sec

            exceeds_scene = est_sec > self.max_scene_seconds
            if exceeds_scene and not suggested_splits:
                suggested_splits.extend(self._suggest_splits_for_text(body, cursor_sec))

            if exceeds_scene or over_limit_stretches:
                over_limit_scenes += 1

            scene_reports.append({
                "scene_index": idx,
                "scene_title": title,
                "start_seconds": round(cursor_sec, 1),
                "word_count": word_count,
                "estimated_seconds": est_sec,
                "exceeds_scene_limit": exceeds_scene,
                "over_limit_stretches": over_limit_stretches,
                "suggested_split_points": suggested_splits,
            })
            cursor_sec += est_sec

        return {
            "status": "ok",
            "scene_count": len(scene_reports),
            "over_limit_scene_count": over_limit_scenes,
            "total_estimated_seconds": round(cursor_sec, 2),
            "scenes": scene_reports,
            "thresholds": {
                "avg_wpm": self.avg_wpm,
                "max_seconds_without_cut": self.max_seconds_without_cut,
                "max_scene_seconds": self.max_scene_seconds,
                "split_target_seconds": self.split_target_seconds,
            },
            "heuristic_note": self.heuristic_note,
        }

    def analyze_script(self, script_text: str) -> Dict[str, Any]:
        """
        Analyzes narration text for pacing rhythm, estimated duration,
        cumulative-timestamp visual/sound cut cues, and per-scene pacing.
        """
        stripped = (script_text or "").strip()
        if not stripped:
            return {
                "total_word_count": 0,
                "estimated_duration_sec": 0.0,
                "estimated_duration_formatted": "0m 0s",
                "avg_wpm": self.avg_wpm,
                "target_wpm_range": [self.target_wpm_min, self.target_wpm_max],
                "max_seconds_without_cut": self.max_seconds_without_cut,
                "pacing_rating": "INSUFFICIENT_TEXT",
                "danger_zone_count": 0,
                "danger_zones": [],
                "annotated_script_with_cues": "",
                "scene_report": self.analyze_scenes(""),
                "heuristic_note": self.heuristic_note,
            }

        words = stripped.split()
        word_count = len(words)
        estimated_duration_sec = round(word_count / self.words_per_second, 2)

        sentences = [s for s in re.split(r"(?<=[.!?])\s+", stripped) if s.strip()]

        cues_injected: List[str] = []
        segment_words = 0
        cumulative_words = 0
        current_block: List[str] = []
        danger_zones: List[Dict[str, Any]] = []

        for sentence in sentences:
            s_len = len(sentence.split())
            s_duration = s_len / self.words_per_second

            if s_duration > self.max_seconds_without_cut:
                danger_zones.append({
                    "sentence": sentence,
                    "duration_seconds": round(s_duration, 1),
                    "start_seconds": round(cumulative_words / self.words_per_second, 1),
                    "issue": (
                        f"Exceeds {self.max_seconds_without_cut}s rule-of-thumb cut limit "
                        "without a planned visual change."
                    ),
                })

            segment_words += s_len
            cumulative_words += s_len
            current_block.append(sentence)

            if (segment_words / self.words_per_second) >= self.max_seconds_without_cut:
                time_mark = round(cumulative_words / self.words_per_second, 1)
                cues_injected.append(f"[CUE @ {time_mark}s: Visual Cut / Sound Cue]")
                cues_injected.append(" ".join(current_block))
                current_block = []
                segment_words = 0

        if current_block:
            cues_injected.append(" ".join(current_block))

        annotated_script = "\n\n".join(cues_injected)

        dz_count = len(danger_zones)
        if dz_count <= self.excellent_max_dz:
            pacing_rating = "EXCELLENT"
        elif dz_count <= self.moderate_max_dz:
            pacing_rating = "MODERATE - CUT CUES REQUIRED"
        else:
            pacing_rating = "SLUGGISH - RETENTION DROP RISK"

        return {
            "total_word_count": word_count,
            "estimated_duration_sec": estimated_duration_sec,
            "estimated_duration_formatted": f"{int(estimated_duration_sec // 60)}m {int(estimated_duration_sec % 60)}s",
            "avg_wpm": self.avg_wpm,
            "target_wpm_range": [self.target_wpm_min, self.target_wpm_max],
            "max_seconds_without_cut": self.max_seconds_without_cut,
            "pacing_rating": pacing_rating,
            "danger_zone_count": dz_count,
            "danger_zones": danger_zones,
            "annotated_script_with_cues": annotated_script,
            "scene_report": self.analyze_scenes(stripped),
            "heuristic_note": self.heuristic_note,
        }
