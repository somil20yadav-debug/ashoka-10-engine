"""MCP bridge: the TypeScript MCP server shells out to `a10 mcp-call <tool> <json>`
and this module runs the REAL Python engine, returning one JSON object.
This replaces the old acknowledgement-only MCP behaviour.
"""

import json
from typing import Any, Dict

from core.production import build_production_pack, style_lock
from core.queue import record_result


def mcp_call(tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
    args = args or {}
    if tool == "a10_debate":
        from core.engine import Ashoka10Engine
        proposal = str(args.get("proposal") or "").strip()
        if not proposal:
            raise ValueError("a10_debate requires 'proposal'")
        engine = Ashoka10Engine(offline_only=bool(args.get("offline", False)))
        result = engine.run_debate(
            proposal,
            offline=bool(args.get("offline", False)),
            mode=str(args.get("mode", "full")),
            niche=args.get("niche"),
            fmt=str(args.get("format", "long")),
        )
        return {"tool": tool, "status": result["status"], "score": result["score"],
                "rubric_version": result["rubric_version"], "archive_path": result["archive_path"],
                "supporting_evidence": result["supporting_evidence"][:3],
                "token_usage": result["token_usage"],
                "production_pack": result.get("production_pack"),
                "confirmation_gate": result["confirmation_gate"]}
    if tool == "a10_check":
        from core.engine import Ashoka10Engine
        engine = Ashoka10Engine(offline_only=bool(args.get("offline", False)))
        result = engine.check_area(str(args.get("area", "FULL")), str(args.get("content", "")),
                                   offline=bool(args.get("offline", False)))
        result.pop("evidence", None)  # keep MCP replies compact
        return {"tool": tool, **result}
    if tool == "a10_pack":
        style = style_lock(args.get("reference_image", ""), args.get("style", ""),
                           args.get("character_sheet", ""))
        return {"tool": tool, **build_production_pack(
            str(args.get("topic", "")), script_text=args.get("script_text"),
            fmt=str(args.get("format", "long")), niche=str(args.get("niche", "history")), style=style)}
    if tool == "a10_post_mortem":
        # Real recording into the learning loop (was acknowledgement-only before).
        return {"tool": tool, **record_result(
            title=str(args.get("topic", "")), views=int(args.get("views", 0)),
            ctr_percent=args.get("ctr_percent"), avd_seconds=args.get("avd_seconds"),
            retention_30s_percent=args.get("retention_30s_percent"))}
    raise ValueError(f"Unknown A10 MCP tool: {tool}. Available: a10_debate, a10_check, a10_pack, a10_post_mortem")


def mcp_call_json(tool: str, payload: str) -> str:
    try:
        args = json.loads(payload) if payload else {}
        return json.dumps(mcp_call(tool, args), ensure_ascii=False)
    except Exception as exc:  # clear error back to the IDE, never a stack dump
        return json.dumps({"tool": tool, "error": f"{type(exc).__name__}: {exc}"})
