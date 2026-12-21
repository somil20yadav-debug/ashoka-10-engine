"""
Ashoka-10 Engine (A10) - Local Dossier & Archiving Subsystem
Redesigned summary-first layout:
1. One-page Executive Summary (verdict, top 3 evidence points, top risks, usage)
2. Packaging & Creative Spec (titles, thumbnail prompt, 60s hook, Shorts, poll)
3. 100-Point Scorecard & Full 3-Round Transcript
Exports DEBATE_TRANSCRIPT.md, PRODUCTION_DOSSIER.docx (or .txt), SCORECARD.json, and ASSET_SPEC.txt.
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import get_archive_dir

try:
    from docx import Document
    from docx.shared import Pt, RGBColor
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False


def sanitize_folder_name(name: str) -> str:
    """Sanitize title for cross-platform filesystem safety."""
    cleaned = re.sub(r"[^\w\s-]", "", name).strip()
    return re.sub(r"[-\s]+", "_", cleaned)[:40] or "session"


def _format_evidence_lines(verdict: dict) -> List[str]:
    supporting = verdict.get("supporting_evidence", [])[:3]
    lines: List[str] = []
    for item in supporting:
        if item.get("type") == "competitor_video":
            lines.append(
                f"[{item.get('title')}]({item.get('url')}) ({item.get('channel')}) — "
                f"views={item.get('views')}, median={item.get('channel_median_views')}, "
                f"outlier_ratio={item.get('outlier_ratio')}"
            )
        elif item.get("type") == "saturation_vs_demand":
            lines.append(
                f"Saturation/Demand: {item.get('assessment')} "
                f"(sample_size={item.get('sample_size')}, median_views={item.get('median_views')}, "
                f"outliers={item.get('outlier_count')})"
            )
        else:
            lines.append(item.get("note") or json.dumps(item, ensure_ascii=False))
    if not lines:
        lines.append("insufficient data (sample_size=0)")
    return lines


class A10Archiver:
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = Path(base_dir) if base_dir else get_archive_dir()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def archive_session(
        self,
        title: str,
        full_transcript: str,
        scorecard: dict,
        verdict: dict,
        asset_spec: Optional[dict] = None,
        token_usage: Optional[Dict[str, Any]] = None,
        recon: Optional[Dict[str, Any]] = None,
        policy_scan: Optional[Dict[str, Any]] = None,
        evidence_bundle: Optional[Dict[str, Any]] = None,
        cadence: Optional[Dict[str, Any]] = None,
        production_pack: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """
        Creates a dedicated subfolder on local disk with summary-first dossiers:
        1. DEBATE_TRANSCRIPT.md
        2. PRODUCTION_DOSSIER.docx (or .txt fallback)
        3. SCORECARD.json
        4. ASSET_SPEC.txt
        """
        now = datetime.now()
        date_short = now.strftime("%Y-%m-%d")
        time_short = now.strftime("%Y-%m-%d %H:%M")
        folder_name = f"{date_short}_{sanitize_folder_name(title)}"
        session_dir = self.base_dir / folder_name
        session_dir.mkdir(parents=True, exist_ok=True)

        rubric_version = scorecard.get("rubric_version") or verdict.get("rubric_version", "unknown")
        usage = token_usage or {}
        top_evidence = _format_evidence_lines(verdict)
        top_risks = verdict.get("top_risks", [])[:3]

        # 1. Summary-first Markdown Dossier & Transcript
        md_path = session_dir / "DEBATE_TRANSCRIPT.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write("# ASHOKA-10 ENGINE (A10) — ONE-PAGE EXECUTIVE SUMMARY\n\n")
            f.write(f"- **Topic:** {title}\n")
            f.write(f"- **Timestamp:** {time_short}\n")
            f.write(f"- **Verdict:** **{verdict.get('status', 'REVISE')}** ({scorecard.get('total_score', 'N/A')}/100 | Rubric v{rubric_version})\n")
            if verdict.get("winning_angle"):
                f.write(f"- **Winning Angle:** {verdict['winning_angle']}\n")
            if usage:
                f.write(
                    f"- **Usage & Cost:** mode={usage.get('mode', 'unknown')} | "
                    f"tokens={usage.get('total_tokens', 0)} | "
                    f"est_cost_usd=${usage.get('estimated_cost_usd', 0.0):.6f}\n"
                )

            f.write("\n### Top 3 Evidence Points\n")
            for idx, ev in enumerate(top_evidence, start=1):
                f.write(f"{idx}. {ev}\n")

            f.write("\n### Top Risks\n")
            if top_risks:
                for idx, r in enumerate(top_risks, start=1):
                    f.write(f"{idx}. {r}\n")
            else:
                f.write("1. No critical risks flagged.\n")

            if asset_spec:
                f.write("\n---\n\n## PACKAGING & CREATIVE SPEC\n\n")
                for key, val in asset_spec.items():
                    f.write(f"### {key}\n{val}\n\n")

            f.write("\n---\n\n## COUNCIL TRANSCRIPT & SCORECARD\n\n")
            f.write(full_transcript)

        # 2. JSON Scorecard & Telemetry
        json_path = session_dir / "SCORECARD.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "topic": title,
                    "timestamp": time_short,
                    "rubric_version": rubric_version,
                    "scorecard": scorecard,
                    "verdict": verdict,
                    "asset_spec": asset_spec or {},
                    "token_usage": usage,
                    "recon": recon,
                    "policy_scan": policy_scan,
                    "cadence": cadence,
                    "evidence_bundle": evidence_bundle,
                    "production_pack": production_pack,
                },
                f,
                indent=2,
            )

        # 3. Microsoft Word Document (.docx) or fallback
        docx_path = session_dir / "PRODUCTION_DOSSIER.docx"
        if HAS_DOCX:
            self._generate_word_doc(
                docx_path,
                title,
                time_short,
                full_transcript,
                scorecard,
                verdict,
                asset_spec,
                usage,
                top_evidence,
                top_risks,
            )
        else:
            fallback_path = session_dir / "PRODUCTION_DOSSIER.txt"
            with open(fallback_path, "w", encoding="utf-8") as f:
                f.write("THE ASHOKA-10 ENGINE (A10) — ONE-PAGE SUMMARY\n")
                f.write(f"Topic: {title}\nTimestamp: {time_short}\nRubric: {rubric_version}\n")
                f.write(f"Verdict: {verdict.get('status', 'REVISE')} ({scorecard.get('total_score', 'N/A')}/100)\n")
                f.write("Top Evidence:\n" + "\n".join(f"- {e}" for e in top_evidence) + "\n")
                f.write("Top Risks:\n" + "\n".join(f"- {r}" for r in top_risks) + "\n")
                f.write("=" * 60 + "\n\n")
                if asset_spec:
                    for key, val in asset_spec.items():
                        f.write(f"[{key}]\n{val}\n\n")
                f.write("=" * 60 + "\n\n")
                f.write(full_transcript)

        # 4. Asset Specification
        if asset_spec:
            spec_path = session_dir / "ASSET_SPEC.txt"
            with open(spec_path, "w", encoding="utf-8") as f:
                f.write("ASHOKA-10 PRODUCTION SPECIFICATION\n")
                f.write(f"Generated: {time_short}\n")
                f.write(f"Rubric Version: {rubric_version}\n")
                f.write(f"Topic: {title}\n")
                f.write("=" * 50 + "\n\n")
                for key, val in asset_spec.items():
                    f.write(f"[{key.upper()}]\n{val}\n\n")

        # 5. One-pack handoff file a downstream tool can pick up directly
        if production_pack:
            with open(session_dir / "PRODUCTION_PACK.json", "w", encoding="utf-8") as f:
                json.dump(production_pack, f, indent=2, ensure_ascii=False)

        return session_dir

    def _generate_word_doc(
        self,
        file_path: Path,
        title: str,
        timestamp: str,
        transcript: str,
        scorecard: dict,
        verdict: dict,
        asset_spec: Optional[dict] = None,
        token_usage: Optional[Dict[str, Any]] = None,
        top_evidence: Optional[List[str]] = None,
        top_risks: Optional[List[str]] = None,
    ) -> None:
        """Generates a summary-first styled Microsoft Word (.docx) dossier."""
        doc = Document()
        rubric_version = scorecard.get("rubric_version") or verdict.get("rubric_version", "unknown")
        usage = token_usage or {}

        title_p = doc.add_paragraph()
        run = title_p.add_run("THE ASHOKA-10 ENGINE (A10)")
        run.bold = True
        run.font.size = Pt(20)
        run.font.color.rgb = RGBColor(180, 20, 20)

        sub_p = doc.add_paragraph()
        sub_run = sub_p.add_run("One-Page Executive Summary & Production Dossier")
        sub_run.italic = True
        sub_run.font.size = Pt(11)

        meta_rows = [
            ("Documented Topic", title),
            ("Execution Timestamp", timestamp),
            ("Rubric Version", rubric_version),
            ("Algorithmic Score", f"{scorecard.get('total_score', 'N/A')} / 100"),
            ("Final Verdict", verdict.get("status", "REVISE")),
            (
                "Token & Cost Telemetry",
                f"{usage.get('total_tokens', 0)} tokens (${usage.get('estimated_cost_usd', 0.0):.6f}) "
                f"[{usage.get('mode', 'unknown')}]",
            ),
        ]
        meta_table = doc.add_table(rows=len(meta_rows), cols=2)
        meta_table.style = "Table Grid"
        for idx, (label, val) in enumerate(meta_rows):
            meta_table.rows[idx].cells[0].paragraphs[0].add_run(label).bold = True
            meta_table.rows[idx].cells[1].paragraphs[0].add_run(str(val))

        doc.add_heading("Top 3 Evidence Points", level=2)
        for ev in (top_evidence or _format_evidence_lines(verdict)):
            doc.add_paragraph(ev, style="List Bullet")

        doc.add_heading("Top Risks", level=2)
        for r in (top_risks or verdict.get("top_risks", [])[:3] or ["No critical risks flagged."]):
            doc.add_paragraph(str(r), style="List Bullet")

        if asset_spec:
            doc.add_heading("1. Packaging & Creative Specifications", level=1)
            for key, val in asset_spec.items():
                p = doc.add_paragraph()
                p.add_run(f"{key}: ").bold = True
                p.add_run(str(val))

        doc.add_heading("2. 100-Point Algorithmic Scorecard", level=1)
        if "breakdown" in scorecard:
            s_table = doc.add_table(rows=1, cols=3)
            s_table.style = "Table Grid"
            hdr = s_table.rows[0].cells
            hdr[0].paragraphs[0].add_run("Metric").bold = True
            hdr[1].paragraphs[0].add_run("Weight").bold = True
            hdr[2].paragraphs[0].add_run("Awarded").bold = True
            for metric, pts in scorecard["breakdown"].items():
                row = s_table.add_row().cells
                row[0].paragraphs[0].add_run(metric)
                row[1].paragraphs[0].add_run(f"{pts.get('weight', '')} pts")
                row[2].paragraphs[0].add_run(f"{pts.get('score', '')} pts")

        doc.add_heading("3. Three-Round Emergency Meeting Transcript", level=1)
        for line in transcript.split("\n"):
            p = doc.add_paragraph(line)
            p.paragraph_format.space_after = Pt(2)

        doc.add_heading("4. Creator Sovereign Confirmation", level=1)
        confirm_p = doc.add_paragraph()
        c_run = confirm_p.add_run(
            '"I am ready with all shot breakdowns, scene cues, and asset specifications. '
            'If you say YES, I will proceed."'
        )
        c_run.bold = True
        c_run.font.color.rgb = RGBColor(0, 100, 200)

        doc.save(file_path)
