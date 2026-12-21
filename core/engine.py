"""
The Ashoka-10 Engine (A10) - Dynamic Multi-Agent Orchestrator
Executes 3-round adversarial debates grounded in structured JSON evidence:
- Scoped evidence visibility per ministry (prompt declares exact visible slice)
- Young Viewer red-team citation enforcement (uncited = tagged 'opinion', weighted lower)
- 100-point rubric scoring & verdict evaluation from config/rubric.yaml
- Token/cost tracking and SQLite + Dossier archiving
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.archiver import A10Archiver
from core.auth import verify_authorization
from core.config import (
    get_default_user_id,
    get_default_workspace_id,
    load_channels,
    load_rubric,
    load_settings,
    load_youtube_policy,
)
from core.db import get_connection, init_db
from core.evidence import (
    build_evidence_bundle,
    extract_supporting_evidence,
    scope_evidence_for_ministry,
    verify_evidence_citation,
)
from core.gateway import DirectModelGateway
from core.linters.cadence import RetentionCadenceAnalyzer
from core.niches import get_niche_profile, ministry_mandate
from core.production import build_production_pack, style_lock
from core.linters.yellow_dollar import YellowDollarScanner
from core.youtube_recon import YouTubeCompetitorRecon


def _safe_print(msg: str) -> None:
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="replace").decode("ascii"))


def evaluate_verdict(avg_score: int, approvals: int, rubric: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Single source of truth verdict evaluator backed by config/rubric.yaml."""
    rubric = rubric or load_rubric()
    verdicts = rubric["verdicts"]
    green_cfg = verdicts["greenlit"]
    revise_cfg = verdicts["revise"]

    if avg_score >= int(green_cfg["min_score"]) and approvals >= int(green_cfg.get("min_approvals", 0)):
        return {
            "status": green_cfg["label"],
            "description": green_cfg.get("description", ""),
            "rubric_version": rubric["version"],
        }
    if avg_score >= int(revise_cfg["min_score"]):
        return {
            "status": revise_cfg["label"],
            "description": revise_cfg.get("description", ""),
            "rubric_version": rubric["version"],
        }
    return {
        "status": verdicts["rejected"]["label"],
        "description": verdicts["rejected"].get("description", ""),
        "rubric_version": rubric["version"],
    }


def compute_scorecard(
    votes: List[Dict[str, Any]],
    rubric: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Computes the 100-point rubric breakdown using per-vote weights (e.g., uncited opinions weighted lower)."""
    rubric = rubric or load_rubric()
    bounds = rubric.get("score_bounds", {"min": 0, "max": 100})
    min_s, max_s = int(bounds.get("min", 0)), int(bounds.get("max", 100))

    vote_by_id = {v["ministry_id"]: v for v in votes}
    total_w = sum(float(v.get("weight_applied", 1.0)) for v in votes) or 1.0
    weighted_mean = round(
        sum(float(v["score"]) * float(v.get("weight_applied", 1.0)) for v in votes) / total_w,
        2,
    )

    breakdown: Dict[str, Dict[str, Any]] = {}
    weighted_total = 0.0

    for dim in rubric["dimensions"]:
        weight = int(dim["weight"])
        mapped = [vote_by_id[m_id] for m_id in dim.get("primary_ministries", []) if m_id in vote_by_id]
        if mapped:
            m_w = sum(float(v.get("weight_applied", 1.0)) for v in mapped) or 1.0
            dim_pct = sum(float(v["score"]) * float(v.get("weight_applied", 1.0)) for v in mapped) / m_w
        else:
            dim_pct = weighted_mean
        dim_pct = max(min_s, min(max_s, dim_pct))
        awarded = round((dim_pct / 100.0) * weight)
        weighted_total += (dim_pct / 100.0) * weight
        breakdown[dim["name"]] = {
            "weight": weight,
            "score": awarded,
            "raw_percent": round(dim_pct, 1),
            "primary_ministries": dim.get("primary_ministries", []),
        }

    total_score = max(min_s, min(max_s, round(weighted_total)))
    return {
        "rubric_version": rubric["version"],
        "total_score": total_score,
        "weighted_mean": weighted_mean,
        "breakdown": breakdown,
    }


class MinistryAgent:
    """Autonomous ministry agent with scoped data visibility and explicit prompt declaration."""

    def __init__(
        self,
        ministry_id: str,
        name: str,
        mandate: str,
        gateway: DirectModelGateway,
        visible_evidence: Optional[List[str]] = None,
        channel_name: str = "Echoes Unsealed",
        score_bounds: Optional[Dict[str, int]] = None,
    ):
        self.id = ministry_id
        self.name = name
        self.mandate = mandate
        self.gateway = gateway
        self.visible_evidence = visible_evidence or ["topic"]
        self.score_bounds = score_bounds or {"min": 0, "max": 100}

        scope_str = ", ".join(self.visible_evidence)
        citation_rule = ""
        if self.id == "11" or "Young Viewer" in self.name:
            citation_rule = (
                "\nRED-TEAM CITATION RULE: For EVERY criticism you make, you MUST cite concrete evidence "
                "from your visible data slice (e.g., a video URL/ID, view count, outlier ratio, repeated "
                "comment question, or measured cadence number). Uncited criticisms will be tagged as 'opinion' "
                "and weighted lower in the final score."
            )

        self.system_prompt = (
            f"You are Ministry {self.id}: {self.name} of the Ashoka-10 Council for '{channel_name}'.\n"
            f"Your Mandatory Judging Focus: {self.mandate}.\n"
            f"Visible Data Scope: You may ONLY rely on the following structured evidence fields: [{scope_str}]. "
            "Do not invent metrics outside your visible scope; if a field says 'insufficient data', state it.\n"
            "Operational Doctrine: You are in an adversarial Emergency Meeting. Do NOT be polite. "
            "Attack weaknesses, demand evidence, expose boring elements, and enforce high standards for YouTube growth and advertiser safety."
            f"{citation_rule}"
        )

    def speak(
        self,
        round_title: str,
        topic: str,
        context: str,
        evidence_slice: Optional[Dict[str, Any]] = None,
    ) -> str:
        ev_json = json.dumps(evidence_slice or {"topic": topic}, ensure_ascii=False)
        prompt = (
            f"Topic on the Table: '{topic}'\n"
            f"Meeting Phase: {round_title}\n"
            f"Your Scoped Evidence JSON (only data visible to {self.name}):\n{ev_json}\n\n"
            f"Preceding Debate Arguments:\n{context}\n\n"
            f"Provide your concise, timed statement (max 2-3 sentences) strictly representing your mandate as {self.name}."
        )
        return self.gateway.call_agent(self.system_prompt, prompt)

    def cast_vote(
        self,
        topic: str,
        debate_summary: str,
        evidence_slice: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ev_json = json.dumps(evidence_slice or {"topic": topic}, ensure_ascii=False)
        prompt = (
            f"Topic: '{topic}'\n"
            f"ROUND 3 — FINAL BINDING VOTE\n"
            f"Your Scoped Evidence JSON (only data visible to {self.name}):\n{ev_json}\n\n"
            f"Full Debate Summary:\n{debate_summary}\n\n"
            "Deliver your final binding vote as a raw JSON object with keys:\n"
            '{"verdict": "APPROVE"|"REJECT"|"REVISE", "evidence": "string", "risk": "string", "score": 0-100}'
        )
        raw_output = self.gateway.call_agent(self.system_prompt, prompt, max_tokens=220)

        verdict = "REVISE"
        score = 75
        evidence = "No structured evidence returned."
        risk = "Execution pacing."

        try:
            json_str = re.search(r"\{.*\}", raw_output, re.DOTALL)
            data = json.loads(json_str.group(0)) if json_str else json.loads(raw_output)
            verdict = str(data.get("verdict", "REVISE")).upper()
            if verdict not in {"APPROVE", "REJECT", "REVISE"}:
                verdict = "REVISE"
            score = int(data.get("score", 75))
            evidence = str(data.get("evidence", evidence))
            risk = str(data.get("risk", risk))
        except Exception:
            v_match = re.search(r"\b(APPROVE|REJECT|REVISE)\b", raw_output, re.IGNORECASE)
            s_match = re.search(r'"?score"?\s*[:=]\s*(\d{1,3})', raw_output, re.IGNORECASE)
            if v_match:
                verdict = v_match.group(1).upper()
            if s_match:
                score = int(s_match.group(1))

        min_b = int(self.score_bounds.get("min", 0))
        max_b = int(self.score_bounds.get("max", 100))
        return {
            "ministry_id": self.id,
            "ministry_name": self.name,
            "verdict": verdict,
            "score": max(min_b, min(max_b, score)),
            "evidence": evidence,
            "risk": risk,
            "raw_statement": raw_output.replace("\n", " | "),
            "evidence_tag": "standard",
            "weight_applied": 1.0,
        }


class Ashoka10Engine:
    def __init__(
        self,
        offline_only: bool = False,
        gateway: Optional[DirectModelGateway] = None,
        archiver: Optional[A10Archiver] = None,
        youtube_recon: Optional[YouTubeCompetitorRecon] = None,
    ):
        self.settings = load_settings()
        self.rubric = load_rubric()
        self.channels = load_channels()
        self.policy_config = load_youtube_policy()

        init_db()

        self.offline_only = offline_only
        self.gateway = gateway or DirectModelGateway(offline_only=offline_only)
        self.archiver = archiver or A10Archiver()
        self.yellow_scanner = YellowDollarScanner(self.settings)
        self.cadence_analyzer = RetentionCadenceAnalyzer(settings=self.settings)
        self.youtube_recon = youtube_recon or YouTubeCompetitorRecon()

        council_cfg = self.settings["council"]
        self.round_1_speakers: List[str] = list(council_cfg["round_1_speakers"])
        self.round_2_speakers: List[str] = list(council_cfg["round_2_speakers"])
        self.voting_ministries: List[str] = list(council_cfg["voting_ministries"])
        self.five_ministry_cfg: Dict[str, List[str]] = council_cfg.get(
            "five_ministry_mode",
            {
                "round_1_speakers": ["04", "11"],
                "round_2_speakers": ["01", "08", "05"],
                "voting_ministries": ["01", "04", "05", "08", "11"],
            },
        )
        self.confirmation_gate_prompt: str = council_cfg["confirmation_gate_prompt"]
        self.yv_uncited_weight = float(council_cfg.get("young_viewer_uncited_weight", 0.5))
        self.yv_cited_weight = float(council_cfg.get("young_viewer_cited_weight", 1.0))

        self.channel_name = self.channels.get("own_channel", {}).get("name", "Echoes Unsealed")
        self.bounds = self.rubric.get("score_bounds", {"min": 0, "max": 100})
        self.roster_meta = [
            (m["id"], m["name"], m["mandate"])
            for m in council_cfg["ministries"]
        ]
        self.agents = self._build_agents(get_niche_profile(None))

    def _build_agents(self, profile):
        council_cfg = self.settings["council"]
        return {
            m["id"]: MinistryAgent(
                m["id"],
                m["name"],
                ministry_mandate(m, profile),
                self.gateway,
                visible_evidence=m.get("visible_evidence", ["topic"]),
                channel_name=self.channel_name,
                score_bounds=self.bounds,
            )
            for m in council_cfg["ministries"]
        }

    def run_debate(
        self,
        proposal: str,
        caller_id: str = "owner",
        offline: Optional[bool] = None,
        script_text: Optional[str] = None,
        mode: str = "full",
        workspace_id: Optional[str] = None,
        user_id: Optional[str] = None,
        niche: Optional[str] = None,
        fmt: str = "long",
        style: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Executes a debate in 'full', '5_ministry', or 'single_prompt' baseline mode."""
        eff_user = user_id or caller_id or get_default_user_id()
        eff_workspace = workspace_id or get_default_workspace_id()
        if not verify_authorization(eff_user):
            raise PermissionError("Caller is unauthorized to convene the Ashoka-10 Council.")

        normalized_mode = (mode or "full").strip().lower()
        if normalized_mode not in {"full", "5_ministry", "single_prompt"}:
            raise ValueError(f"Unsupported mode '{mode}'. Expected 'full', '5_ministry', or 'single_prompt'.")

        profile = get_niche_profile(niche)
        self.agents = self._build_agents(profile)
        use_offline = self.offline_only if offline is None else offline
        prev_offline = self.gateway.offline_only
        self.gateway.offline_only = use_offline
        self.gateway.reset_run_usage()

        try:
            _safe_print(f"\n[A10] CONVENING THE ASHOKA-10 SESSION (mode={normalized_mode})")
            _safe_print(f"Proposal: '{proposal}'\n" + "=" * 65)

            policy = self.yellow_scanner.scan_text(script_text or proposal)
            cadence = self.cadence_analyzer.analyze_script(script_text) if script_text else None
            evidence_bundle = build_evidence_bundle(
                topic=proposal,
                script_text=script_text,
                offline_only=use_offline,
                recon=self.youtube_recon,
                policy_scan=policy,
                cadence=cadence,
            )
            recon = self.youtube_recon.analyze_topic_saturation(proposal, offline_only=use_offline)

            _safe_print(
                f"Evidence Bundle: Status={evidence_bundle['status']} | "
                f"Sample Size={evidence_bundle['sample_size']} | "
                f"Outliers={evidence_bundle['outliers'].get('outlier_count', 0)}"
            )
            _safe_print(
                f"Policy Check (heuristic): Status={policy['status']} | Risk Score={policy['risk_score']}"
            )

            votes: List[Dict[str, Any]] = []
            r1_yv_citation = None

            if normalized_mode == "single_prompt":
                sp_sys = (
                    "You are the Ashoka-10 Single-Prompt Baseline evaluator. "
                    "Evaluate the documentary proposal strictly from the provided JSON evidence and rubric."
                )
                sp_user = (
                    f"SINGLE-PROMPT BASELINE\n"
                    f"Topic: '{proposal}'\n"
                    f"Rubric Dimensions: {json.dumps([d['name'] for d in self.rubric['dimensions']])}\n"
                    f"Evidence JSON:\n{json.dumps(evidence_bundle, ensure_ascii=False)[:3500]}\n\n"
                    "Return raw JSON ONLY with keys: "
                    '{"verdict": "APPROVE"|"REJECT"|"REVISE", "score": 0-100, '
                    '"winning_angle": "string", "evidence": "string", "risk": "string"}'
                )
                raw_sp = self.gateway.call_agent(sp_sys, sp_user, max_tokens=350)
                sp_verdict = "REVISE"
                sp_score = 75
                sp_angle = f"Single-prompt angle on {proposal}"
                sp_ev = "Evaluated via single-prompt baseline."
                sp_risk = "No multi-agent cross-examination."
                try:
                    m = re.search(r"\{.*\}", raw_sp, re.DOTALL)
                    parsed = json.loads(m.group(0)) if m else json.loads(raw_sp)
                    sp_verdict = str(parsed.get("verdict", sp_verdict)).upper()
                    if sp_verdict not in {"APPROVE", "REJECT", "REVISE"}:
                        sp_verdict = "REVISE"
                    sp_score = int(parsed.get("score", sp_score))
                    sp_angle = str(parsed.get("winning_angle", sp_angle))
                    sp_ev = str(parsed.get("evidence", sp_ev))
                    sp_risk = str(parsed.get("risk", sp_risk))
                except Exception:
                    v_m = re.search(r"\b(APPROVE|REJECT|REVISE)\b", raw_sp, re.IGNORECASE)
                    s_m = re.search(r'"?score"?\s*[:=]\s*(\d{1,3})', raw_sp, re.IGNORECASE)
                    if v_m:
                        sp_verdict = v_m.group(1).upper()
                    if s_m:
                        sp_score = int(s_m.group(1))

                bounds = self.rubric.get("score_bounds", {"min": 0, "max": 100})
                sp_score = max(int(bounds.get("min", 0)), min(int(bounds.get("max", 100)), sp_score))
                votes = [
                    {
                        "ministry_id": "SP",
                        "ministry_name": "Single-Prompt Baseline",
                        "verdict": sp_verdict,
                        "score": sp_score,
                        "evidence": sp_ev,
                        "risk": sp_risk,
                        "raw_statement": raw_sp.replace("\n", " | "),
                        "evidence_tag": "baseline",
                        "weight_applied": 1.0,
                    }
                ]
                full_transcript = (
                    f"### SINGLE-PROMPT BASELINE EVALUATION\n"
                    f"**Proposal:** \"{proposal}\"\n"
                    f"- **Verdict:** [{sp_verdict} | {sp_score}/100]\n"
                    f"- **Winning Angle:** {sp_angle}\n"
                    f"- **Evidence:** {sp_ev}\n"
                    f"- **Risk:** {sp_risk}"
                )
                scorecard = compute_scorecard(votes, self.rubric)
                avg_score = scorecard["total_score"]
                approvals = len(self.voting_ministries) if sp_verdict == "APPROVE" else 0
                rejections = 1 if sp_verdict == "REJECT" else 0
                revises = 1 if sp_verdict == "REVISE" else 0
                winning_angle_text = sp_angle
            else:
                if normalized_mode == "5_ministry":
                    r1_ids = list(self.five_ministry_cfg["round_1_speakers"])
                    r2_ids = list(self.five_ministry_cfg["round_2_speakers"])
                    vote_ids = list(self.five_ministry_cfg["voting_ministries"])
                else:
                    r1_ids = self.round_1_speakers
                    r2_ids = self.round_2_speakers
                    vote_ids = self.voting_ministries

                transcript_sections: List[str] = []
                current_context = (
                    f"Proposal: {proposal}. "
                    f"Evidence Status: {evidence_bundle['status']} (SampleSize={evidence_bundle['sample_size']}). "
                    f"Policy Heuristic: {policy['status']} (Risk={policy['risk_score']})."
                )
                if cadence:
                    current_context += (
                        f" Cadence Heuristic ({cadence['avg_wpm']} WPM): {cadence['pacing_rating']}, "
                        f"DangerZones={cadence['danger_zone_count']}."
                    )

                # ROUND 1: THE ACCUSATION TABLE
                r1_buffer = [f"### ROUND 1: THE ACCUSATION TABLE\n**[PROPOSAL INTRODUCED]**: \"{proposal}\"\n"]
                for s_id in r1_ids:
                    agent = self.agents[s_id]
                    ev_slice = scope_evidence_for_ministry(evidence_bundle, agent.visible_evidence)
                    statement = agent.speak(
                        "ROUND 1: THE ACCUSATION TABLE", proposal, current_context, evidence_slice=ev_slice
                    )
                    tag_prefix = ""
                    if s_id == "11":
                        cit = verify_evidence_citation(statement, evidence_bundle)
                        r1_yv_citation = cit
                        tag_prefix = f"[{cit['tag'].upper()}] "
                    r1_buffer.append(f"- **Ministry {agent.id} ({agent.name})**: {tag_prefix}\"{statement}\"")
                    current_context += f"\n{agent.name}: {statement}"
                transcript_sections.append("\n".join(r1_buffer))

                # ROUND 2: CROSS-EXAMINATION & RECEIPTS
                r2_buffer = ["\n### ROUND 2: CROSS-EXAMINATION & RECEIPTS\n"]
                for s_id in r2_ids:
                    agent = self.agents[s_id]
                    ev_slice = scope_evidence_for_ministry(evidence_bundle, agent.visible_evidence)
                    statement = agent.speak(
                        "ROUND 2: CROSS-EXAMINATION & EVIDENCE", proposal, current_context, evidence_slice=ev_slice
                    )
                    r2_buffer.append(f"- **Ministry {agent.id} ({agent.name})**: \"{statement}\"")
                    current_context += f"\n{agent.name}: {statement}"
                transcript_sections.append("\n".join(r2_buffer))

                # ROUND 3: PARALLEL VOTING TABLE
                r3_buffer = ["\n### ROUND 3: THE VOTING TABLE & CLOSING REPORTS\n"]
                with ThreadPoolExecutor(max_workers=len(vote_ids)) as executor:
                    future_to_agent = {
                        executor.submit(
                            self.agents[v_id].cast_vote,
                            proposal,
                            current_context,
                            scope_evidence_for_ministry(evidence_bundle, self.agents[v_id].visible_evidence),
                        ): v_id
                        for v_id in vote_ids
                    }
                    for future in as_completed(future_to_agent):
                        vote_data = future.result()
                        if vote_data["ministry_id"] == "11":
                            cit = verify_evidence_citation(
                                f"{vote_data['evidence']} {vote_data['risk']}", evidence_bundle
                            )
                            if cit["tag"] == "evidence_cited":
                                vote_data["evidence_tag"] = "evidence_cited"
                                vote_data["weight_applied"] = self.yv_cited_weight
                            else:
                                vote_data["evidence_tag"] = "opinion"
                                vote_data["weight_applied"] = self.yv_uncited_weight
                        votes.append(vote_data)

                votes.sort(key=lambda x: x["ministry_id"])
                for v in votes:
                    tag_note = (
                        f" | Tag={v['evidence_tag']} (w={v['weight_applied']})"
                        if v["ministry_id"] == "11"
                        else ""
                    )
                    r3_buffer.append(
                        f"- **Ministry {v['ministry_id']} ({v['ministry_name']})**: "
                        f"[{v['verdict']} | {v['score']}/100{tag_note}] | Evidence: {v['evidence']} | Risk: {v['risk']}"
                    )
                transcript_sections.append("\n".join(r3_buffer))
                full_transcript = "\n".join(transcript_sections)

                scorecard = compute_scorecard(votes, self.rubric)
                avg_score = scorecard["total_score"]
                approvals = sum(1 for v in votes if v["verdict"] == "APPROVE")
                rejections = sum(1 for v in votes if v["verdict"] == "REJECT")
                revises = sum(1 for v in votes if v["verdict"] == "REVISE")
                winning_angle_text = f"Inverted Insider Perspective on {proposal}"

            verdict_eval = evaluate_verdict(avg_score, approvals, self.rubric)
            status = verdict_eval["status"]
            supporting_evidence = extract_supporting_evidence(evidence_bundle)

            top_risks: List[str] = []
            for v in votes:
                r = (v.get("risk") or "").strip()
                if r and r not in top_risks:
                    top_risks.append(f"{v['ministry_name']}: {r}")
            if policy.get("violations_found", 0) > 0:
                top_risks.insert(0, f"Policy heuristic flagged {policy['violations_found']} phrase(s) (risk={policy['risk_score']}).")
            if cadence and cadence.get("scene_report", {}).get("over_limit_scene_count", 0) > 0:
                top_risks.insert(0, f"Cadence heuristic flagged {cadence['scene_report']['over_limit_scene_count']} over-limit scene(s).")

            verdict = {
                "status": status,
                "mode": normalized_mode,
                "rubric_version": self.rubric["version"],
                "winning_angle": winning_angle_text,
                "vote_tally": f"{approvals} APPROVE / {revises} REVISE / {rejections} REJECT",
                "supporting_evidence": supporting_evidence,
                "top_risks": top_risks[:3],
                "young_viewer_r1_tag": r1_yv_citation["tag"] if r1_yv_citation else None,
                "next_action": "Review Production Dossier and seek Creator Confirmation.",
            }

            production_pack = build_production_pack(
                proposal, script_text=script_text, fmt=fmt,
                niche=profile["id"], style=style or style_lock(),
            )
            pack_titles = [t["title"] for t in production_pack["packaging"]["titles"]]
            asset_spec = {
                "Title Option A (Curiosity Gap)": pack_titles[0],
                "Title Option B (High Stakes Drama)": pack_titles[1],
                "Title Option C": pack_titles[2],
                "Thumbnail Concept Prompt": production_pack["packaging"]["thumbnails"][0]["prompt"],
                "First 60s Hook Script": production_pack["scenes"][0]["caption"] if production_pack["scenes"] else proposal,
                "Hook Score (heuristic)": str(production_pack["hook_score"]),
                "Scene Format": f"v{production_pack['scene_format_version']} | {len(production_pack['scenes'])} scenes | {production_pack['motion_policy']}",
                "Series Plan": "; ".join(p["title"] for p in production_pack["series"]["parts"]),
            }

            token_usage = self.gateway.get_run_usage()

            saved_dir = self.archiver.archive_session(
                title=proposal,
                full_transcript=full_transcript,
                scorecard=scorecard,
                verdict=verdict,
                asset_spec=asset_spec,
                token_usage=token_usage,
                recon=recon,
                policy_scan=policy,
                evidence_bundle=evidence_bundle,
                cadence=cadence,
                production_pack=production_pack,
            )

            model_used = ", ".join(token_usage["models_used"]) or "deterministic_fallback"
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO debates (
                        topic, created_at, status, total_score, winning_angle, archive_folder,
                        rubric_version, prompt_tokens, completion_tokens, total_tokens,
                        estimated_cost_usd, model_used, gateway_mode, evidence_json,
                        workspace_id, user_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        proposal,
                        datetime.now().strftime("%Y-%m-%d %H:%M"),
                        status,
                        avg_score,
                        verdict["winning_angle"],
                        str(saved_dir),
                        self.rubric["version"],
                        token_usage["prompt_tokens"],
                        token_usage["completion_tokens"],
                        token_usage["total_tokens"],
                        token_usage["estimated_cost_usd"],
                        model_used,
                        token_usage["mode"],
                        json.dumps(evidence_bundle, ensure_ascii=False),
                        eff_workspace,
                        eff_user,
                    ),
                )
                debate_id = cursor.lastrowid

                for v in votes:
                    cursor.execute(
                        """
                        INSERT INTO ministry_votes (
                            debate_id, ministry_id, ministry_name, round_num,
                            verdict, evidence, fatal_risk, alternative, score,
                            evidence_tag, weight_applied, workspace_id, user_id
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            debate_id,
                            v["ministry_id"],
                            v["ministry_name"],
                            3,
                            v["verdict"],
                            v["evidence"],
                            v["risk"],
                            None,
                            v["score"],
                            v.get("evidence_tag", "standard"),
                            v.get("weight_applied", 1.0),
                            eff_workspace,
                            eff_user,
                        ),
                    )

                for dim_name, dim_data in scorecard["breakdown"].items():
                    cursor.execute(
                        """
                        INSERT INTO scorecards (debate_id, dimension, weight, awarded, workspace_id, user_id)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (debate_id, dim_name, dim_data["weight"], dim_data["score"], eff_workspace, eff_user),
                    )

                cursor.execute(
                    """
                    INSERT INTO a10_runs (
                        debate_id, topic, mode, rubric_version, predicted_score, status,
                        prompt_tokens, completion_tokens, total_tokens, estimated_cost_usd,
                        model_used, gateway_mode, created_at, workspace_id, user_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        debate_id,
                        proposal,
                        normalized_mode,
                        self.rubric["version"],
                        avg_score,
                        status,
                        token_usage["prompt_tokens"],
                        token_usage["completion_tokens"],
                        token_usage["total_tokens"],
                        token_usage["estimated_cost_usd"],
                        model_used,
                        token_usage["mode"],
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        eff_workspace,
                        eff_user,
                    ),
                )
                a10_run_id = cursor.lastrowid
                conn.commit()

            return {
                "debate_id": debate_id,
                "a10_run_id": a10_run_id,
                "mode": normalized_mode,
                "status": status,
                "score": avg_score,
                "rubric_version": self.rubric["version"],
                "archive_path": str(saved_dir),
                "transcript": full_transcript,
                "winning_angle": verdict["winning_angle"],
                "supporting_evidence": supporting_evidence,
                "evidence_bundle": evidence_bundle,
                "scorecard": scorecard,
                "token_usage": token_usage,
                "recon": recon,
                "policy_scan": policy,
                "cadence": cadence,
                "confirmation_gate": self.confirmation_gate_prompt,
                "niche": profile["id"],
                "format": production_pack["format"],
                "production_pack": production_pack,
            }
        finally:
            self.gateway.offline_only = prev_offline

    def check_area(self, area: str, content: str, offline: Optional[bool] = None, niche: Optional[str] = None) -> Dict[str, Any]:
        """Runs real specialist checks with scoped evidence visibility."""
        area_up = area.strip().upper()
        profile = get_niche_profile(niche)
        self.agents = self._build_agents(profile)
        use_offline = self.offline_only if offline is None else offline
        prev_offline = self.gateway.offline_only
        self.gateway.offline_only = use_offline
        self.gateway.reset_run_usage()

        area_ministries = {
            "TOPIC": ["01", "03", "07", "10"],
            "SCRIPT": ["01", "02", "05"],
            "TITLE": ["03", "04", "10"],
            "THUMBNAIL": ["03", "04", "09", "10"],
            "PRODUCTION": ["02", "05", "06"],
            "MONETIZATION": ["07", "08", "09"],
            "FULL": [m_id for m_id, _, _ in self.roster_meta],
        }
        if area_up not in area_ministries:
            raise ValueError(f"Unsupported check area '{area}'. Expected one of: {list(area_ministries)}")

        try:
            policy = self.yellow_scanner.scan_text(content) if area_up in ("SCRIPT", "MONETIZATION", "FULL") else None
            cadence = self.cadence_analyzer.analyze_script(content) if area_up in ("SCRIPT", "PRODUCTION", "FULL") else None
            evidence_bundle = build_evidence_bundle(
                topic=content[:120],
                script_text=content if area_up in ("SCRIPT", "PRODUCTION", "FULL") else None,
                offline_only=use_offline,
                recon=self.youtube_recon,
                policy_scan=policy,
                cadence=cadence,
            )

            result: Dict[str, Any] = {
                "area": area_up,
                "rubric_version": self.rubric["version"],
                "evidence": evidence_bundle,
            }
            if area_up in ("TOPIC", "FULL"):
                result["recon"] = self.youtube_recon.analyze_topic_saturation(content, offline_only=use_offline)
            if policy is not None:
                result["yellow_dollar"] = policy
            if cadence is not None:
                result["cadence"] = cadence

            feedback = []
            for m_id in area_ministries[area_up]:
                agent = self.agents[m_id]
                ev_slice = scope_evidence_for_ministry(evidence_bundle, agent.visible_evidence)
                statement = agent.speak(
                    f"SPECIALIST CHECK ({area_up})",
                    content[:200],
                    "Targeted specialist check.",
                    evidence_slice=ev_slice,
                )
                feedback.append({"ministry_id": m_id, "ministry_name": agent.name, "feedback": statement})

            result["ministry_feedback"] = feedback
            result["token_usage"] = self.gateway.get_run_usage()
            return result
        finally:
            self.gateway.offline_only = prev_offline
