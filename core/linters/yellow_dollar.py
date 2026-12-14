"""
The Ashoka-10 Engine (A10) - "Yellow Dollar" Demonetization Scanner
Heuristic rule-of-thumb keyword scanner against YouTube Advertiser-Friendly guidelines.
Rules, weights, and thresholds are loaded from config/settings.yaml.
"""

import re
from typing import Any, Dict, List

from core.config import load_settings


class YellowDollarScanner:
    def __init__(self, settings: Dict[str, Any] = None):
        cfg = (settings or load_settings()).get("yellow_dollar", {})
        self.rules = cfg.get("triggers", {})
        self.severity_weights = cfg.get("severity_weights", {"CRITICAL": 30, "HIGH": 15, "MEDIUM": 5})
        thresholds = cfg.get("thresholds", {})
        self.green_max_risk = int(thresholds.get("green_max_risk", 24))
        self.yellow_max_risk = int(thresholds.get("yellow_max_risk", 59))
        self.heuristic_note = cfg.get(
            "heuristic_note",
            "Keyword/regex rule of thumb based on public advertiser-friendly guidelines; not an official YouTube decision.",
        )

    def scan_text(self, text: str) -> Dict[str, Any]:
        """Scans narration text and returns flagged violations with recommended swaps."""
        violations: List[Dict[str, Any]] = []
        total_risk_score = 0
        replacements_by_span: List[tuple] = []

        for _, cat_data in self.rules.items():
            severity = cat_data.get("severity", "MEDIUM")
            risk_pts = int(self.severity_weights.get(severity, 5))
            subs = {k.lower(): v for k, v in cat_data.get("substitutions", {}).items()}

            for pattern in cat_data.get("patterns", []):
                for match in re.finditer(pattern, text, re.IGNORECASE):
                    word = match.group(0)
                    replacement = subs.get(word.lower(), f"[REVISE: {word}]")
                    total_risk_score += risk_pts
                    violations.append({
                        "flagged_phrase": word,
                        "category": cat_data.get("category", "Policy Trigger"),
                        "severity": severity,
                        "safe_alternative": replacement,
                        "position": match.span(),
                    })
                    replacements_by_span.append((match.start(), match.end(), replacement))

        # Apply span replacements from right to left so offsets stay valid
        clean_chars = list(text)
        seen_spans = set()
        for start, end, replacement in sorted(replacements_by_span, key=lambda x: x[0], reverse=True):
            if (start, end) in seen_spans:
                continue
            seen_spans.add((start, end))
            clean_chars[start:end] = list(replacement)
        clean_text = "".join(clean_chars)

        if total_risk_score <= self.green_max_risk:
            monetization_tier = "GREEN_DOLLAR"
        elif total_risk_score <= self.yellow_max_risk:
            monetization_tier = "YELLOW_DOLLAR_RISK"
        else:
            monetization_tier = "DEMONETIZATION_ALERT"

        return {
            "status": monetization_tier,
            "risk_score": total_risk_score,
            "violations_found": len(violations),
            "flagged_items": violations,
            "sanitized_script_preview": clean_text,
            "heuristic_note": self.heuristic_note,
        }
