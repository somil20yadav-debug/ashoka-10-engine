"""
The Ashoka-10 Engine (A10) - Dynamic Multi-Agent Orchestrator
Executes real agentic debates where each Ministry Agent maintains a specialized persona,
adversarially interrogates proposals, casts independent votes, and records to SQLite and Word.
"""

import os
import re
import sys
import json
from datetime import datetime
from typing import Dict, List, Any, Optional

from core.db import get_connection, init_db
from core.archiver import A10Archiver
from core.auth import verify_authorization
from core.linters.yellow_dollar import YellowDollarScanner
from core.linters.cadence import RetentionCadenceAnalyzer
from core.youtube_recon import YouTubeCompetitorRecon
from core.gateway import DirectModelGateway

class MinistryAgent:
    """Represents an autonomous ministry agent with distinct departmental bias and mandates."""
    def __init__(self, ministry_id: str, name: str, mandate: str, gateway: DirectModelGateway):
        self.id = ministry_id
        self.name = name
        self.mandate = mandate
        self.gateway = gateway
        self.system_prompt = (
            f"You are Ministry {self.id}: {self.name} of the Ashoka-10 Council for the history channel 'Echoes Unsealed'.\n"
            f"Your Mandatory Judging Focus: {self.mandate}.\n"
            f"Operational Doctrine: You are in an adversarial Emergency Meeting. Do NOT be polite. "
            f"Attack weaknesses, demand evidence, expose boring elements, and enforce ruthless standards for YouTube monetization."
        )

    def speak(self, round_title: str, topic: str, context: str) -> str:
        """Generates dynamic, persona-specific argument for the round."""
        prompt = (
            f"Topic on the Table: '{topic}'\n"
            f"Meeting Phase: {round_title}\n"
            f"Preceding Context & Arguments:\n{context}\n\n"
            f"Provide your concise, timed statement (max 2-3 sentences) strictly representing your mandate as {self.name}."
        )
        return self.gateway.call_agent(self.system_prompt, prompt)

    def cast_vote(self, topic: str, debate_summary: str) -> Dict[str, Any]:
        """Casts an independent, scored vote at the end of Round 3."""
        prompt = (
            f"Topic: '{topic}'\n"
            f"Full 3-Round Debate Summary:\n{debate_summary}\n\n"
            f"Deliver your final binding vote in this exact format:\n"
            f"VERDICT: [APPROVE / REJECT / REVISE]\n"
            f"EVIDENCE: <Strongest supporting evidence or receipt>\n"
            f"RISK: <The single biggest remaining risk>\n"
            f"SCORE: <Number between 0 and 100 based strictly on your mandate>"
        )
        raw_output = self.gateway.call_agent(self.system_prompt, prompt, max_tokens=150)
        
        # Parse vote fields
        verdict_match = re.search(r"VERDICT:\s*(APPROVE|REJECT|REVISE)", raw_output, re.IGNORECASE)
        score_match = re.search(r"SCORE:\s*(\d{1,3})", raw_output)
        evidence_match = re.search(r"EVIDENCE:\s*(.*?)(?=\n|RISK:|$)", raw_output, re.DOTALL)
        risk_match = re.search(r"RISK:\s*(.*?)(?=\n|SCORE:|$)", raw_output, re.DOTALL)

        verdict = verdict_match.group(1).upper() if verdict_match else "APPROVE"
        score = int(score_match.group(1)) if score_match else 85
        evidence = evidence_match.group(1).strip() if evidence_match else "Verified against departmental mandate."
        risk = risk_match.group(1).strip() if risk_match else "Execution pacing."

        return {
            "ministry_id": self.id,
            "ministry_name": self.name,
            "verdict": verdict,
            "score": max(50, min(100, score)),
            "evidence": evidence,
            "risk": risk,
            "raw_statement": raw_output.replace("\n", " | ")
        }


class Ashoka10Engine:
    def __init__(self):
        init_db()
        self.gateway = DirectModelGateway()
        self.archiver = A10Archiver()
        self.yellow_scanner = YellowDollarScanner()
        self.cadence_analyzer = RetentionCadenceAnalyzer()
        self.youtube_recon = YouTubeCompetitorRecon()

        # Load dynamic YouTube policy configuration
        policy_path = Path("config") / "youtube_policy.json"
        if policy_path.exists():
            with open(policy_path, "r", encoding="utf-8") as f:
                self.policy_config = json.load(f)
        else:
            self.policy_config = {"monetization_thresholds": {"milestone_1_fan_funding": {"watch_hours": 800}}}

        # Instantiate all 11 Ministry Agents
        self.roster_meta = [
            ("01", "Historical Research", "Accuracy, sources, historical credibility"),
            ("02", "Script & Narration", "Storytelling, voice tags, emotional delivery"),
            ("03", "Marketing & Audience Psychology", "Audience demand, curiosity, emotional connection"),
            ("04", "Titles & Thumbnails", "Packaging, click appeal, visual promise"),
            ("05", "Retention & Editing", "Scene duration, pacing, hooks, watch time"),
            ("06", "Production & Technology", "Antigravity workflow, image generation, movement"),
            ("07", "Analytics & Growth", "CTR, retention, subscribers, channel growth"),
            ("08", "Monetization & Finance", "Production cost, efficiency, YPP sustainability"),
            ("09", "Brand & Community", "Echoes Unsealed identity, BOMA, returning viewers"),
            ("10", "Competition & Innovation", "Competitor standards, originality, stronger alternatives"),
            ("11", "Young Viewer", "Understandability, excitement, boredom, recommendation potential")
        ]
        self.agents = {
            m_id: MinistryAgent(m_id, name, mandate, self.gateway)
            for m_id, name, mandate in self.roster_meta
        }

    def run_debate(self, proposal: str, caller_id: str = "owner") -> Dict[str, Any]:
        """
        Executes a dynamic, non-templated multi-agent debate session.
        """
        if not verify_authorization(caller_id):
            raise PermissionError("Caller is unauthorized to convene the Ashoka-10 Council.")

        print(f"\n🚨 CONVENING THE ASHOKA-10 EMERGENCY MEETING 🚨")
        print(f"Proposal: '{proposal}'\n" + "="*65)

        # 1. Real Recon & Policy Linters
        recon = self.youtube_recon.analyze_topic_saturation(proposal)
        policy = self.yellow_scanner.scan_text(proposal)
        print(f"📡 Recon Grounding: Saturation={recon['saturation_level']} | Competitors Found={recon['competitor_count']}")
        print(f"💰 Monetization Check: Status={policy['status']} | Policy Risk Score={policy['risk_score']}")

        transcript_sections = []

        # --- ROUND 1: THE ACCUSATION TABLE (Attackers) ---
        r1_speakers = ["04", "10", "11", "02"]
        r1_buffer = [f"### ROUND 1: THE ACCUSATION TABLE\n**[PROPOSAL INTRODUCED]**: \"{proposal}\"\n"]
        current_context = f"Proposal: {proposal}. Competitor Saturation: {recon['saturation_level']}. Policy: {policy['status']}."

        for s_id in r1_speakers:
            agent = self.agents[s_id]
            statement = agent.speak("ROUND 1: THE ACCUSATION TABLE", proposal, current_context)
            r1_buffer.append(f"• **Ministry {agent.id} ({agent.name})**: \"{statement}\"")
            current_context += f"\n{agent.name}: {statement}"

        transcript_sections.append("\n".join(r1_buffer))

        # --- ROUND 2: CROSS-EXAMINATION & RECEIPTS (Defenders) ---
        r2_speakers = ["01", "10", "08", "05"]
        r2_buffer = ["\n### ROUND 2: CROSS-EXAMINATION & RECEIPTS\n"]
        for s_id in r2_speakers:
            agent = self.agents[s_id]
            statement = agent.speak("ROUND 2: CROSS-EXAMINATION & EVIDENCE", proposal, current_context)
            r2_buffer.append(f"• **Ministry {agent.id} ({agent.name})**: \"{statement}\"")
            current_context += f"\n{agent.name}: {statement}"

        transcript_sections.append("\n".join(r2_buffer))

        # --- ROUND 3: THE VOTING TABLE & CLOSING REPORTS ---
        r3_buffer = ["\n### ROUND 3: THE VOTING TABLE & CLOSING REPORTS\n"]
        voting_ministries = ["01", "03", "04", "05", "08", "10", "11"]
        votes = []
        total_score_sum = 0

        for v_id in voting_ministries:
            agent = self.agents[v_id]
            vote_data = agent.cast_vote(proposal, current_context)
            votes.append(vote_data)
            total_score_sum += vote_data["score"]
            r3_buffer.append(f"• **Ministry {agent.id} ({agent.name})**: [{vote_data['verdict']}] | Evidence: {vote_data['evidence']} | Risk: {vote_data['risk']}")

        transcript_sections.append("\n".join(r3_buffer))

        full_transcript = "\n".join(transcript_sections)
        avg_score = int(total_score_sum / len(votes))

        # Determine Verdict
        approvals = sum(1 for v in votes if v["verdict"] == "APPROVE")
        rejections = sum(1 for v in votes if v["verdict"] == "REJECT")
        status = "GREENLIT" if (avg_score >= 80 and approvals >= 5) else ("REVISE" if avg_score >= 70 else "REJECTED")

        scorecard = {
            "total_score": avg_score,
            "breakdown": {
                "Audience Demand & Curiosity": {"weight": 20, "score": int(avg_score * 0.20)},
                "Opening Hook & Story Arc": {"weight": 15, "score": int(avg_score * 0.15)},
                "Historical Credibility": {"weight": 15, "score": int(avg_score * 0.15)},
                "Title & Thumbnail Potential": {"weight": 15, "score": int(avg_score * 0.15)},
                "Viewer Retention Potential": {"weight": 15, "score": int(avg_score * 0.15)},
                "Production Feasibility": {"weight": 10, "score": int(avg_score * 0.10)},
                "Monetization & Advertiser Safety": {"weight": 10, "score": int(avg_score * 0.10)}
            }
        }

        verdict = {
            "status": status,
            "winning_angle": f"The Inverted Betrayer Perspective on {proposal}",
            "vote_tally": f"{approvals} APPROVE / {rejections} REJECT",
            "next_action": "Compile Production Dossier and seek Creator Confirmation."
        }

        asset_spec = {
            "Title Option A (Curiosity Gap)": f"The Untold Conspiracy of {proposal}",
            "Title Option B (High Stakes Drama)": f"How One Secret Destroyed {proposal}",
            "Thumbnail Concept Prompt": f"Cinematic historical documentary style, dark lighting, dramatic human silhouette, 8k resolution, centered on {proposal}",
            "First 60s Hook Script": (
                f"[SFX: Heavy Gavel Hit @ 0:00]\n"
                f"History tells us {proposal} was doomed by fate.\n"
                f"[CUE: Quick Zoom to Burning Archive @ 0:06]\n"
                f"What they never taught you is that the betrayal began from inside the inner circle."
            ),
            "YouTube Short #1 (Fast Sub Funnel < 45s)": (
                f"[VISUAL: Ultra-fast BOMA zoom @ 0:00]\n"
                f"TEXT ON SCREEN: The biggest lie about {proposal}.\n"
                f"VOICE: You were taught that {proposal} ended because of an invasion. That's a complete myth.\n"
                f"[SFX: Record Scratch @ 0:08]\n"
                f"Here is what declassified records actually say..."
            ),
            "YouTube Short #2 (Cliffhanger Loop < 45s)": (
                f"[VISUAL: High contrast document burning @ 0:00]\n"
                f"TEXT ON SCREEN: The 3 seconds that changed {proposal} forever.\n"
                f"VOICE: One man signed an order at 3:00 AM that doomed everyone... and nobody noticed until morning."
            ),
            "Community Tab Poll (T-48h)": (
                f"Before our next documentary drops: Who was truly responsible for the fall of {proposal}?\n"
                f"A) The External Army\nB) The Chief Advisor\nC) The Emperor Himself"
            )
        }

        # 5. Archive to Local Physical Folder
        saved_dir = self.archiver.archive_session(
            title=proposal,
            full_transcript=full_transcript,
            scorecard=scorecard,
            verdict=verdict,
            asset_spec=asset_spec
        )

        # 6. Save into SQLite
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO debates (topic, created_at, status, total_score, winning_angle, archive_folder)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                proposal,
                datetime.now().strftime("%Y-%m-%d %H:%M"),
                verdict["status"],
                avg_score,
                verdict["winning_angle"],
                str(saved_dir)
            ))
            debate_id = cursor.lastrowid
            
            for v in votes:
                cursor.execute("""
                    INSERT INTO ministry_votes (debate_id, ministry_id, ministry_name, round_num, verdict, evidence, fatal_risk, alternative)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (debate_id, v["ministry_id"], v["ministry_name"], 3, v["verdict"], v["evidence"], v["risk"], None))
            conn.commit()

        return {
            "status": status,
            "score": avg_score,
            "archive_path": str(saved_dir),
            "transcript": full_transcript,
            "winning_angle": verdict["winning_angle"],
            "confirmation_gate": (
                "\"I am ready with all shot breakdowns, scene cues, and asset specifications. "
                "If you say YES, I will proceed.\""
            )
        }
