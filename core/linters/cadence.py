"""
The Ashoka-10 Engine (A10) - Retention Cadence & WPM Analyzer
Calculates narration speed, identifies watch-time drop-off danger zones,
and enforces visual scene cut cues every 6–8 seconds.
"""

import re
from typing import Dict, List, Any

# YouTube documentary target: 135 to 155 words per minute
TARGET_WPM_MIN = 135
TARGET_WPM_MAX = 155
MAX_SECONDS_WITHOUT_CUT = 7.5

class RetentionCadenceAnalyzer:
    def __init__(self, avg_wpm: float = 145.0):
        self.avg_wpm = avg_wpm
        self.words_per_second = avg_wpm / 60.0

    def analyze_script(self, script_text: str) -> Dict[str, Any]:
        """
        Analyzes narration text for pacing rhythm, estimated duration,
        and automatically inserts visual/sound cut cues.
        """
        words = script_text.split()
        word_count = len(words)
        estimated_duration_sec = word_count / self.words_per_second

        # Split into sentences
        sentences = re.split(r'(?<=[.!?])\s+', script_text.strip())
        
        cues_injected = []
        accumulated_words = 0
        current_block = []
        danger_zones = []

        for sentence in sentences:
            s_words = sentence.split()
            s_len = len(s_words)
            s_duration = s_len / self.words_per_second

            if s_duration > MAX_SECONDS_WITHOUT_CUT:
                danger_zones.append({
                    "sentence": sentence,
                    "duration_seconds": round(s_duration, 1),
                    "issue": f"Exceeds {MAX_SECONDS_WITHOUT_CUT}s without a planned visual change (High viewer drop-off risk)."
                })

            accumulated_words += s_len
            current_block.append(sentence)

            # Insert cut cue if accumulated time exceeds threshold
            if (accumulated_words / self.words_per_second) >= MAX_SECONDS_WITHOUT_CUT:
                time_mark = round(accumulated_words / self.words_per_second, 1)
                cues_injected.append(f"[CUE @ {time_mark}s: Visual Cut / Sound Cue]")
                cues_injected.append(" ".join(current_block))
                current_block = []
                accumulated_words = 0

        if current_block:
            cues_injected.append(" ".join(current_block))

        annotated_script = "\n\n".join(cues_injected)

        pacing_rating = "EXCELLENT"
        if len(danger_zones) > 3:
            pacing_rating = "SLUGGISH - RETENTION DROP IMMINENT"
        elif len(danger_zones) > 0:
            pacing_rating = "MODERATE - CUT CUES REQUIRED"

        return {
            "total_word_count": word_count,
            "estimated_duration_formatted": f"{int(estimated_duration_sec // 60)}m {int(estimated_duration_sec % 60)}s",
            "pacing_rating": pacing_rating,
            "danger_zone_count": len(danger_zones),
            "danger_zones": danger_zones,
            "annotated_script_with_cues": annotated_script
        }
