"""
Ashoka-10 Engine (A10) - Command Line Interface (CLI)
Supports:
- setup                        (one-command initialization: .env, configs, DB, folders)
- demo [--proposal "..."]      (self-contained offline demo with zero API keys)
- debate <proposal> [options]  (full, 5_ministry, or --single-prompt baseline)
- check <area> <content>       (targeted ministries + heuristics)
- discover --niche "..."       (high-outlier, low-saturation topic gaps)
- confirm <dossier_dir> --yes  (Sovereign Confirmation Gate -> PRODUCTION_HANDOFF.json)
- import-csv <path>            (YouTube Studio CSV -> my_videos)
- post-mortem [--video-id ID]  (predicted vs real outcome report)
- correlation [--metric ...]   (Spearman correlation; 'insufficient data' under n=30)
- recalibrate [--approve-id]   (propose new rubric version; approval-gated)
- eval [--run-missing]         (backtest + ablation across modes)
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import (
    PROJECT_ROOT,
    get_archive_dir,
    get_cache_dir,
    get_db_path,
    load_channels,
    load_rubric,
    load_settings,
)
from core.db import init_db
from core.discover import discover_topic_gaps
from core.engine import Ashoka10Engine, _safe_print
from core.eval import run_eval
from core.gateway import GatewayError
from core.handoff import confirm_and_write_handoff
from core.mcp_bridge import mcp_call_json
from core.niches import list_niches
from core.production import build_production_pack, plan_series, style_lock
from core.storytelling import audit_script, generate_script, plan_storytelling
from core.wizard import run_wizard
from core.backup import run_backup
from core.outcomes import competitor_lessons, import_outcomes_json, lessons
from core.queue import queue_add, queue_list, queue_plan_week, record_result
from core.youtube_recon import YouTubeCompetitorRecon
from core.doctor import run_doctor
from core.learning import (
    approve_rubric_proposal,
    compute_score_correlation,
    generate_all_post_mortems,
    generate_post_mortem,
    import_studio_csv,
    propose_rubric_recalibration,
)


def run_setup(env_path: Optional[Path] = None, env_example_path: Optional[Path] = None) -> Dict[str, Any]:
    """One-command setup: ensures .env, validates configs, initializes DB and directories."""
    target_env = Path(env_path) if env_path else (PROJECT_ROOT / ".env")
    example_env = Path(env_example_path) if env_example_path else (PROJECT_ROOT / ".env.example")

    env_action = "already_exists"
    if not target_env.exists():
        if example_env.exists():
            shutil.copyfile(example_env, target_env)
            env_action = "created_from_example"
        else:
            target_env.write_text("# Ashoka-10 Engine Environment\n", encoding="utf-8")
            env_action = "created_empty"

    rubric = load_rubric()
    settings = load_settings()
    channels = load_channels()

    archive_dir = get_archive_dir()
    cache_dir = get_cache_dir()
    archive_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    db_path = get_db_path()
    init_db(db_path)

    def _is_set(var_name: str) -> bool:
        val = (os.getenv(var_name) or "").strip()
        return bool(val) and not (val.startswith("your_") and val.endswith("_here"))

    return {
        "status": "ready",
        "env_file": str(target_env),
        "env_action": env_action,
        "db_path": str(db_path),
        "archive_dir": str(archive_dir),
        "cache_dir": str(cache_dir),
        "rubric_version": rubric["version"],
        "ministries_configured": len(settings.get("council", {}).get("ministries", [])),
        "reference_competitors": len(channels.get("reference_competitors", [])),
        "api_keys_detected": {
            "GEMINI_API_KEY": _is_set("GEMINI_API_KEY"),
            "ANTHROPIC_API_KEY": _is_set("ANTHROPIC_API_KEY"),
            "OPENAI_API_KEY": _is_set("OPENAI_API_KEY"),
            "YOUTUBE_API_KEY": _is_set("YOUTUBE_API_KEY"),
        },
        "note": "If no LLM key is set, `a10 demo` and `--offline` still run using deterministic fallback.",
    }


MENU = """ASHOKA-10 (A10) — What do you want to do?

  1. Write a script (menu)       a10 wizard
  2. Write a script (direct)     a10 story "<topic>" --write [--minutes 5 | --seconds 37] [--characters "DJ"] [--mode narration|dialogue|both] [--language english|hindi|hinglish]
  3. Will this topic work?       a10 debate "<topic>" [--niche history|stickman|finance|tech] [--format long|shorts]
  4. Check one thing             a10 check TITLE|THUMBNAIL|SCRIPT|TOPIC|MONETIZATION "<content>"
  5. Find new topics             a10 discover --niche "<niche>"
  6. Build a production pack     a10 pack "<topic>" [--format shorts] [--reference img.png] [--style "..."]
  7. Plan a series               a10 series "<topic>" [--parts 4]
  8. Weekly queue                a10 queue add "<topic>" | a10 queue list | a10 queue plan
  9. Record a video result       a10 record-result "<title>" --views 1234 --format shorts --duration 45
 10. Refresh competitor data     a10 refresh --niche "<niche>"
 11. Health check (doctor)       a10 doctor
 12. Demo, no key needed         a10 demo
 13. What won, what died         a10 lessons [--format shorts] [--competitors]
 14. Back up data + config       a10 backup
 15. Send the pack (YES gate)    a10 confirm <dossier_dir> --yes

Niches: {niches}
Config in one file: config/a10.yaml (channel, niche, style)
"""


def _add_script_flags(parser) -> None:
    """Writer choices shared by `story --write` and `pack --write-script`."""
    parser.add_argument("--seconds", type=float, default=None,
                        help="Target script length in seconds (Shorts); "
                             "overrides --minutes")
    parser.add_argument("--characters", type=str, default="",
                        help="Character names, comma-separated, e.g. \"DJ, Aoi\"")
    parser.add_argument("--mode", choices=["narration", "dialogue", "both"],
                        default="narration",
                        help="Spoken lines: narration only, dialogue only, or both")
    parser.add_argument("--language",
                        choices=["english", "hindi", "hinglish"],
                        default="english", help="Script language")


def _characters_arg(value: str):
    return [c.strip() for c in (value or "").split(",") if c.strip()]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="The Ashoka-10 Engine (A10) CLI")
    subparsers = parser.add_subparsers(dest="command", help="Available A10 commands")

    # Setup command
    subparsers.add_parser("setup", help="Initialize .env, validate configs, and prepare SQLite/records")

    # Debate command
    debate_parser = subparsers.add_parser("debate", help="Convene a 3-Round Ashoka-10 Emergency Meeting")
    debate_parser.add_argument("proposal", type=str, help="The topic, title, or script to debate")
    debate_parser.add_argument("--offline", action="store_true", help="Force deterministic offline mode")
    debate_parser.add_argument("--script-file", type=str, default=None, help="Optional path to narration script")
    debate_parser.add_argument(
        "--mode",
        choices=["full", "5_ministry", "single_prompt"],
        default="full",
        help="Execution mode (default: full)",
    )
    debate_parser.add_argument("--single-prompt", action="store_true", help="Run single-prompt baseline")
    debate_parser.add_argument("--five-ministry", action="store_true", help="Run 5-ministry council mode")
    debate_parser.add_argument("--workspace", type=str, default=None, help="Optional workspace_id tag")
    debate_parser.add_argument("--user", type=str, default=None, help="Optional user_id tag")
    debate_parser.add_argument("--niche", type=str, default=None, help="Niche profile: history|stickman|finance|tech|general")
    debate_parser.add_argument("--format", choices=["long", "shorts"], default="long", help="Video format")
    debate_parser.add_argument("--reference", type=str, default="", help="Reference image path for style lock")
    debate_parser.add_argument("--style", type=str, default="", help="Art style description for scene prompts")
    debate_parser.add_argument("--character", type=str, default="", help="Character sheet repeated in every scene")

    # Check command
    check_parser = subparsers.add_parser("check", help="Deploy specialized ministries and linters for targeted audit")
    check_parser.add_argument(
        "area",
        choices=["TOPIC", "SCRIPT", "TITLE", "THUMBNAIL", "PRODUCTION", "MONETIZATION", "FULL"],
        help="Domain to audit",
    )
    check_parser.add_argument("content", type=str, nargs="?", default="", help="The content to audit")
    check_parser.add_argument("--script-file", type=str, default=None, help="Read content from a script file")
    check_parser.add_argument("--offline", action="store_true", help="Force deterministic offline mode")

    # Discover command
    discover_parser = subparsers.add_parser("discover", help="Find high-outlier, low-saturation topic gaps in a niche")
    discover_parser.add_argument("--niche", required=True, type=str, help="Niche or keyword cluster to explore")
    discover_parser.add_argument("--offline", action="store_true", help="Use cached DB rows only (no API calls)")
    discover_parser.add_argument("--limit", type=int, default=10, help="Maximum topic gaps to return")
    discover_parser.add_argument("--include-modifiers", action="store_true",
                                 help="Opt in: also search '<niche> <angle modifier>' queries (default: clean niche only, modifiers returned as suggestions)")

    # Confirm / Handoff command
    confirm_parser = subparsers.add_parser(
        "confirm",
        help="Confirm a dossier with explicit YES to emit PRODUCTION_HANDOFF.json",
    )
    confirm_parser.add_argument("dossier_dir", type=str, help="Path to the archived dossier folder")
    confirm_parser.add_argument("--yes", action="store_true", help="Explicitly confirm YES non-interactively")
    confirm_parser.add_argument("--answer", type=str, default=None, help="Explicit confirmation string (must be 'YES')")

    # Demo command
    demo_parser = subparsers.add_parser("demo", help="Run a self-contained offline A10 demo with no API key")
    demo_parser.add_argument(
        "--proposal",
        type=str,
        default="The Bronze Age Collapse: Who Actually Burned the Cities?",
        help="Optional sample topic for the demo debate",
    )

    # Learning loop commands
    import_parser = subparsers.add_parser("import-csv", help="Import YouTube Studio CSV export into my_videos")
    import_parser.add_argument("csv_path", type=str, help="Path to YouTube Studio CSV export")
    import_parser.add_argument("--run-id", type=int, default=None, help="Optional default a10_run_id to link")
    import_parser.add_argument("--workspace", type=str, default=None, help="Optional workspace_id tag")
    import_parser.add_argument("--user", type=str, default=None, help="Optional user_id tag")

    pm_parser = subparsers.add_parser("post-mortem", help="Generate predicted-vs-real post-mortem report")
    pm_parser.add_argument("--video-id", type=str, default=None, help="my_videos.id or YouTube video_id")

    corr_parser = subparsers.add_parser("correlation", help="Compute Spearman correlation (requires n>=30)")
    corr_parser.add_argument(
        "--metric",
        type=str,
        default="outcome_score",
        choices=["outcome_score", "views", "ctr_percent", "avg_view_duration_seconds", "retention_30s_percent"],
        help="Real outcome metric to correlate against predicted_score",
    )

    recal_parser = subparsers.add_parser(
        "recalibrate",
        help="Propose a new rubric version from empirical data (never auto-applies)",
    )
    recal_parser.add_argument("--approve-id", type=int, default=None, help="Proposal ID to approve")
    recal_parser.add_argument("--yes", action="store_true", help="Explicitly approve applying the proposal")

    # Eval / Ablation command
    eval_parser = subparsers.add_parser(
        "eval",
        help="Backtest and ablate full vs 5_ministry vs single_prompt against real outcomes and cost",
    )
    eval_parser.add_argument(
        "--metric",
        type=str,
        default="outcome_score",
        choices=["outcome_score", "views", "ctr_percent", "avg_view_duration_seconds", "retention_30s_percent"],
        help="Real outcome metric to evaluate against",
    )
    eval_parser.add_argument("--run-missing", action="store_true", help="Run missing modes on linked video topics")
    eval_parser.add_argument("--offline", action="store_true", help="Run missing ablation passes offline")
    subparsers.add_parser("menu", help="Show what A10 can do")
    subparsers.add_parser(
        "wizard",
        help="Interactive menu: one question at a time (topic, long/short, "
             "minutes or seconds, characters, dialogue/narration, language)")
    subparsers.add_parser("doctor", help="Health check: config, keys (set/not set), offline, MCP, cost report")

    pack_parser = subparsers.add_parser("pack", help="Build production pack: scenes, two-image motion, titles, series")
    pack_parser.add_argument("topic", type=str)
    pack_parser.add_argument("--format", choices=["long", "shorts"], default="long")
    pack_parser.add_argument("--niche", type=str, default="history")
    pack_parser.add_argument("--reference", type=str, default="")
    pack_parser.add_argument("--style", type=str, default="")
    pack_parser.add_argument("--character", type=str, default="")
    pack_parser.add_argument("--script-file", type=str, default=None)
    pack_parser.add_argument("--scenes", type=int, default=None,
                             help="Target main-scene count (default: from script length, ~47 for a 199-sentence long script)")
    pack_parser.add_argument("--out", type=str, default=None, help="Write pack JSON to this file")
    pack_parser.add_argument("--write-script", action="store_true",
                             help="A10 writes the narration on the device map")
    pack_parser.add_argument("--minutes", type=float, default=5.0,
                             help="Target script length in minutes (with --write-script)")
    _add_script_flags(pack_parser)

    story_parser = subparsers.add_parser(
        "story", help="Storytelling layer: device map before writing, audit after")
    story_parser.add_argument("topic", type=str)
    story_parser.add_argument("--format", choices=["long", "shorts"], default="long")
    story_parser.add_argument("--scenes", type=int, default=47,
                              help="Planned main-scene count for the device map")
    story_parser.add_argument("--script-file", type=str, default=None,
                              help="Written script to audit against the device catalog")
    story_parser.add_argument("--write", action="store_true",
                              help="Write a full narration script on the device map")
    story_parser.add_argument("--no-lessons", action="store_true",
                              help="Write without applying recorded-outcome lessons")
    story_parser.add_argument("--minutes", type=float, default=5.0,
                              help="Target script length in minutes (with --write)")
    _add_script_flags(story_parser)

    series_parser = subparsers.add_parser("series", help="Plan a 3-5 part series")
    series_parser.add_argument("topic", type=str)
    series_parser.add_argument("--parts", type=int, default=4)

    queue_parser = subparsers.add_parser("queue", help="Weekly topic queue with duplicate guard")
    queue_sub = queue_parser.add_subparsers(dest="queue_command")
    qa = queue_sub.add_parser("add"); qa.add_argument("topic", type=str)
    qa.add_argument("--niche", type=str, default="history")
    qa.add_argument("--format", choices=["long", "shorts"], default="long")
    qa.add_argument("--allow-duplicate", action="store_true")
    queue_sub.add_parser("list")
    qp = queue_sub.add_parser("plan"); qp.add_argument("--per-week", type=int, default=3)

    rr = subparsers.add_parser("record-result", help="Record real views for the learning loop (no CSV needed)")
    rr.add_argument("title", type=str); rr.add_argument("--views", type=int, required=True)
    rr.add_argument("--run-id", type=int, default=None)
    rr.add_argument("--ctr", type=float, default=None)
    rr.add_argument("--avd", type=int, default=None)
    rr.add_argument("--retention-30s", type=float, default=None)
    rr.add_argument("--video-id", type=str, default=None)
    rr.add_argument("--format", choices=["long", "shorts"], default=None,
                    help="Long and Shorts outcomes are learned separately")
    rr.add_argument("--duration", type=int, default=None,
                    help="Video length in seconds; format is derived if omitted")

    io_parser = subparsers.add_parser(
        "import-outcomes",
        help="Import channel video JSON (title/views/secs) into the learning loop")
    io_parser.add_argument("files", nargs="+", type=str)
    les_parser = subparsers.add_parser(
        "lessons", help="What won and what died, per format, from recorded outcomes")
    les_parser.add_argument("--format", choices=["long", "shorts"], default="long")
    bk_parser = subparsers.add_parser(
        "backup", help="Back up the database and config (never keys)")
    bk_parser.add_argument("--to", type=str, default=None,
                           help="Destination folder (default: backups/<time>)")
    les_parser.add_argument("--competitors", action="store_true",
                            help="Lessons from collected competitor videos instead")

    refresh_parser = subparsers.add_parser("refresh", help="Force-refresh competitor data (bypasses cache)")
    refresh_parser.add_argument("--niche", required=True, type=str)
    refresh_parser.add_argument("--limit", type=int, default=10)

    mcp_parser = subparsers.add_parser("mcp-call", help="MCP bridge: run a tool, print one JSON object")
    mcp_parser.add_argument("tool", type=str)
    mcp_parser.add_argument("payload", type=str, nargs="?", default="{}")
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "setup":
            _safe_print(json.dumps(run_setup(), indent=2))
            return 0

        if args.command == "debate":
            script_text = None
            if args.script_file:
                s_path = Path(args.script_file)
                if not s_path.exists():
                    raise FileNotFoundError(f"Script file not found: {s_path}")
                script_text = s_path.read_text(encoding="utf-8")
            chosen_mode = "single_prompt" if args.single_prompt else ("5_ministry" if args.five_ministry else args.mode)
            engine = Ashoka10Engine(offline_only=args.offline)
            result = engine.run_debate(
                args.proposal,
                offline=args.offline,
                script_text=script_text,
                mode=chosen_mode,
                workspace_id=args.workspace,
                user_id=args.user,
                niche=args.niche,
                fmt=args.format,
                style=style_lock(args.reference, args.style, args.character),
            )
            _safe_print(result["transcript"])
            _safe_print("\n" + "=" * 60)
            _safe_print(
                f"VERDICT: {result['status']} | Score: {result['score']}/100 | "
                f"Rubric: v{result['rubric_version']}"
            )
            _safe_print(f"SUPPORTING EVIDENCE: {json.dumps(result.get('supporting_evidence', [])[:3])}")
            u = result["token_usage"]
            _safe_print(
                f"USAGE: mode={u['mode']} | tokens={u['total_tokens']} | "
                f"est_cost=${u['estimated_cost_usd']:.6f} | cache_hits={u['cache_hits']}"
            )
            _safe_print(f"Dossier Saved To: {result['archive_path']}")
            _safe_print("=" * 60)
            _safe_print(f"\nSOVEREIGN CONFIRMATION GATE:\n{result['confirmation_gate']}\n")
            return 0

        if args.command == "check":
            content = args.content
            if args.script_file:
                s_path = Path(args.script_file)
                if not s_path.exists():
                    raise FileNotFoundError(f"Script file not found: {s_path}")
                content = s_path.read_text(encoding="utf-8")
            if not content:
                parser.error("check requires positional content or --script-file")
            engine = Ashoka10Engine(offline_only=args.offline)
            result = engine.check_area(args.area, content, offline=args.offline)
            _safe_print(json.dumps(result, indent=2))
            return 0

        if args.command == "discover":
            res = discover_topic_gaps(niche=args.niche, offline_only=args.offline, max_gaps=args.limit,
                                      include_angle_modifiers=True if args.include_modifiers else None)
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command == "confirm":
            answer = "YES" if args.yes else (args.answer if args.answer is not None else input("Type YES to unlock production handoff: "))
            res = confirm_and_write_handoff(Path(args.dossier_dir), answer)
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command == "demo":
            engine = Ashoka10Engine(offline_only=True)
            result = engine.run_debate(args.proposal, offline=True)
            _safe_print(result["transcript"])
            _safe_print("\n" + "=" * 60)
            _safe_print(
                f"[DEMO] VERDICT: {result['status']} | Score: {result['score']}/100 | "
                f"Rubric: v{result['rubric_version']}"
            )
            _safe_print(
                f"[DEMO] RECON: {result['recon']['status']} "
                f"(sample_size={result['recon']['sample_size']}, saturation={result['recon']['saturation_level']})"
            )
            u = result["token_usage"]
            _safe_print(
                f"[DEMO] USAGE: mode={u['mode']} | tokens={u['total_tokens']} | "
                f"est_cost=${u['estimated_cost_usd']:.6f}"
            )
            _safe_print(f"[DEMO] Dossier Saved To: {result['archive_path']}")
            _safe_print("=" * 60)
            _safe_print(f"\nSOVEREIGN CONFIRMATION GATE:\n{result['confirmation_gate']}\n")
            return 0

        if args.command == "import-csv":
            res = import_studio_csv(
                Path(args.csv_path),
                default_a10_run_id=args.run_id,
                workspace_id=args.workspace,
                user_id=args.user,
            )
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command == "post-mortem":
            res = generate_post_mortem(args.video_id) if args.video_id else generate_all_post_mortems()
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command == "correlation":
            res = compute_score_correlation(metric=args.metric)
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command == "recalibrate":
            if args.approve_id is not None:
                answer = "YES" if args.yes else input("Type YES to apply rubric proposal: ")
                res = approve_rubric_proposal(args.approve_id, answer)
                _safe_print(json.dumps(res, indent=2))
                return 0
            res = propose_rubric_recalibration()
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command == "eval":
            res = run_eval(metric=args.metric, run_missing=args.run_missing, offline_only=args.offline)
            _safe_print(json.dumps(res, indent=2))
            return 0

        if args.command in (None, "menu"):
            _safe_print(MENU.format(niches=", ".join(n["id"] for n in list_niches())))
            return 0
        if args.command == "wizard":
            run_wizard(
                discover_fn=lambda niche: discover_topic_gaps(
                    niche=niche, offline_only=True, max_gaps=5),
                check_fn=lambda area, content: Ashoka10Engine(
                    offline_only=True).check_area(area, content,
                                                  offline=True))
            return 0
        if args.command == "doctor":
            _safe_print(json.dumps(run_doctor(), indent=2)); return 0
        if args.command == "pack":
            script_text = Path(args.script_file).read_text(encoding="utf-8") if args.script_file else None
            pack = build_production_pack(args.topic, script_text=script_text, fmt=args.format,
                                         niche=args.niche, target_scenes=args.scenes,
                                         write_script=args.write_script,
                                         minutes=args.minutes,
                                         seconds=args.seconds,
                                         characters=_characters_arg(args.characters),
                                         mode=args.mode, language=args.language,
                                         style=style_lock(args.reference, args.style, args.character))
            if args.out:
                Path(args.out).write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")
                _safe_print(json.dumps({"status": "PACK_WRITTEN", "path": args.out,
                                        "scenes": len(pack["scenes"]),
                                        "hook_score": pack["hook_score"]["score"]}, indent=2))
            else:
                _safe_print(json.dumps(pack, indent=2, ensure_ascii=False))
            return 0
        if args.command == "story":
            if args.write:
                _safe_print(json.dumps(
                    generate_script(args.topic, minutes=args.minutes,
                                    fmt=args.format, seconds=args.seconds,
                                    characters=_characters_arg(args.characters),
                                    mode=args.mode, language=args.language,
                                    lessons=None if args.no_lessons
                                    else lessons(args.format)),
                    indent=2, ensure_ascii=False))
                return 0
            script_text = Path(args.script_file).read_text(encoding="utf-8") if args.script_file else None
            result = {"plan": plan_storytelling(args.topic, args.scenes,
                                                args.format, script_text)}
            if script_text:
                result["audit"] = audit_script(script_text, args.format,
                                               topic=args.topic)
            _safe_print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if args.command == "series":
            _safe_print(json.dumps(plan_series(args.topic, args.parts), indent=2)); return 0
        if args.command == "queue":
            if args.queue_command == "add":
                _safe_print(json.dumps(queue_add(args.topic, args.niche, args.format, args.allow_duplicate), indent=2))
            elif args.queue_command == "plan":
                _safe_print(json.dumps(queue_plan_week(args.per_week), indent=2))
            else:
                _safe_print(json.dumps(queue_list(), indent=2))
            return 0
        if args.command == "record-result":
            _safe_print(json.dumps(record_result(args.title, args.views, run_id=args.run_id,
                ctr_percent=args.ctr, avd_seconds=args.avd,
                retention_30s_percent=args.retention_30s, video_id=args.video_id,
                fmt=args.format, duration_seconds=args.duration), indent=2)); return 0
        if args.command == "import-outcomes":
            _safe_print(json.dumps(import_outcomes_json(args.files), indent=2)); return 0
        if args.command == "backup":
            _safe_print(json.dumps(run_backup(args.to), indent=2)); return 0
        if args.command == "lessons":
            _safe_print(json.dumps(
                competitor_lessons() if args.competitors else lessons(args.format),
                indent=2, ensure_ascii=False)); return 0
        if args.command == "refresh":
            res = YouTubeCompetitorRecon().collect_competitor_videos(
                args.niche, max_results=args.limit, force_refresh=True)
            _safe_print(json.dumps({k: res.get(k) for k in
                ("status", "reason", "niche_keyword", "sample_size", "cached")}, indent=2)); return 0
        if args.command == "mcp-call":
            _safe_print(mcp_call_json(args.tool, args.payload)); return 0

        parser.print_help()
        return 0

    except (FileNotFoundError, ValueError, PermissionError, GatewayError) as exc:
        _safe_print(f"[A10 ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
