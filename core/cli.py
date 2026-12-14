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
            res = discover_topic_gaps(niche=args.niche, offline_only=args.offline, max_gaps=args.limit)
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

        parser.print_help()
        return 0

    except (FileNotFoundError, ValueError, PermissionError, GatewayError) as exc:
        _safe_print(f"[A10 ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
