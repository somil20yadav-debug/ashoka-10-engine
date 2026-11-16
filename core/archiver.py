"""
Ashoka-10 Engine (A10) - Local Dossier & Archiving Subsystem
Creates timestamped subfolders on disk with Microsoft Word (.docx), Markdown, and JSON records.
"""

import os
import re
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

try:
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def sanitize_folder_name(name: str) -> str:
    """Sanitize title for cross-platform filesystem safety."""
    cleaned = re.sub(r'[^\w\s-]', '', name).strip()
    return re.sub(r'[-\s]+', '_', cleaned)[:40]

class A10Archiver:
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = Path(base_dir) if base_dir else (PROJECT_ROOT / "records")
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def archive_session(self, title: str, full_transcript: str, scorecard: dict, verdict: dict, asset_spec: dict = None) -> Path:
        """
        Creates a dedicated subfolder on local disk and saves:
        1. DEBATE_TRANSCRIPT.md
        2. PRODUCTION_DOSSIER.docx (Microsoft Word)
        3. SCORECARD.json
        4. ASSET_SPEC.txt
        """
        now = datetime.now()
        date_short = now.strftime("%Y-%m-%d")
        time_short = now.strftime("%Y-%m-%d %H:%M")
        folder_name = f"{date_short}_{sanitize_folder_name(title)}"
        session_dir = self.base_dir / folder_name
        session_dir.mkdir(parents=True, exist_ok=True)

        # 1. Save Markdown Transcript
        md_path = session_dir / "DEBATE_TRANSCRIPT.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(f"# ASHOKA-10 ENGINE (A10) — COUNCIL DOSSIER\n\n")
            f.write(f"**TOPIC:** {title}\n")
            f.write(f"**TIMESTAMP:** {time_short}\n")
            f.write(f"**VERDICT:** {verdict.get('status', 'GREENLIT')} (Score: {scorecard.get('total_score', 'N/A')}/100)\n\n")
            f.write(f"---\n\n")
            f.write(full_transcript)

        # 2. Save JSON Scorecard
        json_path = session_dir / "SCORECARD.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump({
                "topic": title,
                "timestamp": time_short,
                "scorecard": scorecard,
                "verdict": verdict
            }, f, indent=2)

        # 3. Save Microsoft Word Document (.docx)
        docx_path = session_dir / "PRODUCTION_DOSSIER.docx"
        if HAS_DOCX:
            self._generate_word_doc(docx_path, title, time_short, full_transcript, scorecard, verdict, asset_spec)
        else:
            # Fallback to rich structured document if docx library is not yet installed
            fallback_path = session_dir / "PRODUCTION_DOSSIER.txt"
            with open(fallback_path, "w", encoding="utf-8") as f:
                f.write(f"THE ASHOKA-10 ENGINE (A10) — OFFICIAL DOSSIER\n")
                f.write(f"Topic: {title}\nTimestamp: {time_short}\nStatus: {verdict.get('status', 'GREENLIT')}\n")
                f.write(f"Score: {scorecard.get('total_score', 'N/A')}/100\n" + "="*60 + "\n\n")
                f.write(full_transcript)

        # 4. Save Asset Specification if provided
        if asset_spec:
            spec_path = session_dir / "ASSET_SPEC.txt"
            with open(spec_path, "w", encoding="utf-8") as f:
                f.write(f"ASHOKA-10 PRODUCTION SPECIFICATION\n")
                f.write(f"Generated: {time_short}\n")
                f.write(f"Topic: {title}\n")
                f.write("="*50 + "\n\n")
                for key, val in asset_spec.items():
                    f.write(f"[{key.upper()}]\n{val}\n\n")

        return session_dir

    def _generate_word_doc(self, file_path: Path, title: str, timestamp: str, transcript: str, scorecard: dict, verdict: dict, asset_spec: dict = None):
        """Generates a styled Microsoft Word (.docx) document."""
        doc = Document()

        # Title Header
        title_p = doc.add_paragraph()
        run = title_p.add_run("THE ASHOKA-10 ENGINE (A10)")
        run.bold = True
        run.font.size = Pt(20)
        run.font.color.rgb = RGBColor(180, 20, 20)

        sub_p = doc.add_paragraph()
        sub_run = sub_p.add_run("Adversarial Multi-Agent Governance Council — Official Dossier")
        sub_run.italic = True
        sub_run.font.size = Pt(11)

        # Metadata Table
        meta_table = doc.add_table(rows=4, cols=2)
        meta_table.style = 'Table Grid'
        metadata = [
            ("Documented Topic", title),
            ("Execution Timestamp", timestamp),
            ("Algorithmic Score", f"{scorecard.get('total_score', 'N/A')} / 100"),
            ("Final CEO Verdict", verdict.get("status", "GREENLIT"))
        ]
        for idx, (label, val) in enumerate(metadata):
            meta_table.rows[idx].cells[0].paragraphs[0].add_run(label).bold = True
            meta_table.rows[idx].cells[1].paragraphs[0].add_run(str(val))

        doc.add_paragraph()

        # Transcript Heading
        doc.add_heading("1. Three-Round Emergency Meeting Transcript", level=1)
        for line in transcript.split("\n"):
            p = doc.add_paragraph(line)
            p.paragraph_format.space_after = Pt(2)

        # Scorecard Breakdown Heading
        doc.add_heading("2. 100-Point Algorithmic Scorecard", level=1)
        if "breakdown" in scorecard:
            s_table = doc.add_table(rows=1, cols=3)
            s_table.style = 'Table Grid'
            hdr = s_table.rows[0].cells
            hdr[0].paragraphs[0].add_run("Metric").bold = True
            hdr[1].paragraphs[0].add_run("Weight").bold = True
            hdr[2].paragraphs[0].add_run("Awarded").bold = True
            for metric, pts in scorecard["breakdown"].items():
                row = s_table.add_row().cells
                row[0].paragraphs[0].add_run(metric)
                row[1].paragraphs[0].add_run(f"{pts.get('weight', '')} pts")
                row[2].paragraphs[0].add_run(f"{pts.get('score', '')} pts")

        # Human-in-the-Loop Confirmation Notice
        doc.add_heading("3. Creator Sovereign Confirmation", level=1)
        confirm_p = doc.add_paragraph()
        c_run = confirm_p.add_run(
            "\"I am ready with all shot breakdowns, scene cues, and asset specifications. "
            "If you say YES, I will proceed.\""
        )
        c_run.bold = True
        c_run.font.color.rgb = RGBColor(0, 100, 200)

        doc.save(file_path)
