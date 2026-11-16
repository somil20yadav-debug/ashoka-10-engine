"""
The Ashoka-10 Engine (A10) - "Yellow Dollar" Demonetization Scanner
Audits script narration against YouTube Advertiser-Friendly Content Guidelines.
Detects demonetization triggers and outputs green-dollar CPM-safe narrative replacements.
"""

import re
from typing import Dict, List, Tuple

# Comprehensive YouTube Advertiser-Friendliness Trigger Taxonomy
TRIGGER_DATABASE = {
    "extreme_violence": {
        "patterns": [
            r"\b(slaughter|massacre|bloodbath|gore|mutilat\w+|decapitat\w+|behead\w+|tortur\w+)\b",
            r"\b(executed by firing squad|brutally murdered|strangled to death)\b"
        ],
        "category": "Graphic & Sensational Violence",
        "severity": "HIGH",
        "substitutions": {
            "slaughtered": "decimated",
            "massacre": "catastrophic downfall",
            "beheaded": "publicly executed",
            "mutilated": "fatally wounded",
            "tortured": "subjected to extreme interrogation",
            "brutally murdered": "assassinated"
        }
    },
    "sensitive_events": {
        "patterns": [
            r"\b(genocide|ethnic cleansing|holocaust|suicide bomber|terrorist attack)\b"
        ],
        "category": "Sensitive Historical Events",
        "severity": "CRITICAL",
        "substitutions": {
            "genocide": "systematic purge",
            "ethnic cleansing": "mass displacement",
            "terrorist attack": "coordinated strike"
        }
    },
    "harmful_substances": {
        "patterns": [
            r"\b(overdose|narcotics cartel|heroin ring|lethal injection|toxic gas leak)\b"
        ],
        "category": "Regulated Substances & Poisons",
        "severity": "MEDIUM",
        "substitutions": {
            "overdose": "fatal chemical exposure",
            "toxic gas leak": "industrial chemical catastrophe"
        }
    }
}

class YellowDollarScanner:
    def __init__(self):
        self.rules = TRIGGER_DATABASE

    def scan_text(self, text: str) -> Dict[str, any]:
        """
        Scans narration text and returns flagged violations with recommended swaps.
        """
        violations = []
        clean_text = text
        total_risk_score = 0

        for cat_key, cat_data in self.rules.items():
            for pattern in cat_data["patterns"]:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    word = match.group(0)
                    severity = cat_data["severity"]
                    risk_pts = 30 if severity == "CRITICAL" else (15 if severity == "HIGH" else 5)
                    total_risk_score += risk_pts

                    # Find safe replacement if available
                    lower_word = word.lower()
                    replacement = cat_data["substitutions"].get(lower_word, f"[REVISE: {word}]")

                    violations.append({
                        "flagged_phrase": word,
                        "category": cat_data["category"],
                        "severity": severity,
                        "safe_alternative": replacement,
                        "position": match.span()
                    })

                    clean_text = re.sub(re.escape(word), replacement, clean_text, flags=re.IGNORECASE)

        is_safe = total_risk_score < 25
        monetization_tier = "GREEN_DOLLAR" if is_safe else ("YELLOW_DOLLAR_RISK" if total_risk_score < 60 else "DEMONETIZATION_ALERT")

        return {
            "status": monetization_tier,
            "risk_score": total_risk_score,
            "violations_found": len(violations),
            "flagged_items": violations,
            "sanitized_script_preview": clean_text
        }
