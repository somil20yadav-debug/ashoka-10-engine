"""Storytelling layer: format skeleton, device map, script audit, writer.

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

This module is the public door. The work lives in three files:
  * core/storytelling_devices.py - catalog, format skeleton, plan
  * core/storytelling_audit.py   - audit a written script, pack shaping
  * core/storytelling_writer.py  - topic-driven offline script writer
Import from here; the split files are implementation detail.
"""

from core.storytelling_audit import (annotate_scenes, audit_script,
                                     key_is_payoff, storytelling_for_pack)
from core.storytelling_devices import (CORE_LONG, CORE_SHORT, DEVICES,
                                       DEVICE_BY_ID, FORMAT_SKELETON,
                                       HEURISTIC_NOTE, plan_storytelling)
from core.storytelling_writer import WORDS_PER_MINUTE, generate_script

__all__ = [
    "CORE_LONG", "CORE_SHORT", "DEVICES", "DEVICE_BY_ID",
    "FORMAT_SKELETON", "HEURISTIC_NOTE", "WORDS_PER_MINUTE",
    "annotate_scenes", "audit_script", "generate_script", "key_is_payoff",
    "plan_storytelling", "storytelling_for_pack",
]
