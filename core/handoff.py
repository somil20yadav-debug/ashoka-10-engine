"""
Ashoka-10 Engine (A10) - Production Pipeline Handoff
Enforces the Sovereign Confirmation Gate: PRODUCTION_HANDOFF.json is written ONLY
after explicit creator confirmation ('YES').
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from core.db import get_connection, init_db


def confirm_and_write_handoff(dossier_dir: Path, confirmation_text: str) -> Dict[str, Any]:
    """
    Validates explicit 'YES' confirmation and writes PRODUCTION_HANDOFF.json
    for downstream video production pipelines.
    """
    if (confirmation_text or "").strip().upper() != "YES":
        raise PermissionError(
            "Sovereign Confirmation Gate blocked handoff: explicit 'YES' confirmation is required."
        )

    dossier_path = Path(dossier_dir)
    scorecard_path = dossier_path / "SCORECARD.json"
    if not scorecard_path.exists():
        raise FileNotFoundError(f"Cannot build handoff; SCORECARD.json not found in {dossier_path}")

    with open(scorecard_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    verdict = data.get("verdict", {})
    scorecard = data.get("scorecard", {})
    asset_spec = data.get("asset_spec", {})

    handoff_payload: Dict[str, Any] = {
        "schema_version": "2.0",
        "source_engine": "ashoka-10",
        "approved_by_human": True,
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
        "rubric_version": data.get("rubric_version") or scorecard.get("rubric_version"),
        "topic": data.get("topic"),
        "verdict": verdict.get("status"),
        "score": scorecard.get("total_score"),
        "winning_angle": verdict.get("winning_angle"),
        "top_risks": verdict.get("top_risks", []),
        "supporting_evidence": verdict.get("supporting_evidence", []),
        "packaging": {
            "titles": [
                asset_spec.get("Title Option A (Curiosity Gap)"),
                asset_spec.get("Title Option B (High Stakes Drama)"),
            ],
            "thumbnail_prompt": asset_spec.get("Thumbnail Concept Prompt"),
            "hook_60s": asset_spec.get("First 60s Hook Script"),
            "shorts": [
                asset_spec.get("YouTube Short #1 (Fast Sub Funnel < 45s)"),
                asset_spec.get("YouTube Short #2 (Cliffhanger Loop < 45s)"),
            ],
            "community_poll": asset_spec.get("Community Tab Poll (T-48h)"),
        },
        "policy_heuristic": data.get("policy_scan"),
        "cadence_heuristic": data.get("cadence"),
        "production_pack": data.get("production_pack"),
        "boundaries": {
            "renders_video": False,
            "handoff_only": True,
        },
    }

    handoff_file = dossier_path / "PRODUCTION_HANDOFF.json"
    with open(handoff_file, "w", encoding="utf-8") as f:
        json.dump(handoff_payload, f, indent=2, ensure_ascii=False)

    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE debates
            SET human_confirmed = 1, handoff_path = ?
            WHERE archive_folder = ?
            """,
            (str(handoff_file), str(dossier_path)),
        )
        conn.commit()

    return {
        "status": "CONFIRMED",
        "handoff_path": str(handoff_file),
        "payload": handoff_payload,
    }
