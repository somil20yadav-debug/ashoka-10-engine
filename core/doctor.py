"""`a10 doctor`: plain-language health check for all three run paths.

Paid API (LLM keys), paid IDE (MCP bridge), and no-key offline. Never prints
key values, only whether each is set. Also reports recorded run cost.
"""

import os
import shutil
import sys
from typing import Any, Dict

from core.config import CONFIG_DIR, PROJECT_ROOT, get_db_path, load_rubric, load_settings, load_user_config
from core.db import get_connection, init_db
from core.niches import list_niches


def _is_set(name: str) -> bool:
    val = (os.getenv(name) or "").strip()
    return bool(val) and not (val.startswith("your_") and val.endswith("_here"))


def run_doctor() -> Dict[str, Any]:
    checks = []

    def check(name: str, ok: bool, detail: str, fix: str = ""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "fix": fix if not ok else ""})

    check("python", sys.version_info >= (3, 10), f"Python {sys.version.split()[0]}", "Install Python 3.10+")
    for fname in ("settings.yaml", "rubric.yaml", "channels.yaml", "niches.yaml", "a10.yaml"):
        check(f"config/{fname}", (CONFIG_DIR / fname).exists(), str(CONFIG_DIR / fname),
              f"Restore config/{fname} from the repo")
    try:
        rubric = load_rubric()
        check("rubric", True, f"rubric v{rubric['version']}, weights sum to 100")
    except Exception as exc:
        check("rubric", False, str(exc), "Fix config/rubric.yaml weights to sum to 100")
    try:
        ministries = load_settings().get("council", {}).get("ministries", [])
        check("council", len(ministries) == 11, f"{len(ministries)} ministries configured")
    except Exception as exc:
        check("council", False, str(exc))

    llm_keys = {k: _is_set(k) for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY")}
    check("paid_api_path", any(llm_keys.values()),
          f"LLM keys set: {[k for k, v in llm_keys.items() if v] or 'none'}",
          "Optional: put one LLM key in .env, or use offline mode")
    from core.youtube_recon import youtube_helper_cmd
    yt_helper = youtube_helper_cmd() is not None
    check("youtube_key", _is_set("YOUTUBE_API_KEY") or yt_helper,
          "YouTube Data API via " + (".env key" if _is_set("YOUTUBE_API_KEY")
                                     else "secure helper bridge" if yt_helper else "nothing"),
          "Optional: add YOUTUBE_API_KEY to .env, or set A10_YOUTUBE_HELPER_CMD to a "
          "helper that holds the key; cached/offline works without either")
    check("offline_path", True, "deterministic fallback always available: `a10 demo` / `--offline`")
    check("mcp_bridge", (PROJECT_ROOT / "src" / "index.ts").exists() and shutil.which("node") is not None,
          "MCP server (src/index.ts) calls the Python engine via `a10 mcp-call`",
          "Install Node.js and run `npm install && npm run build` for the paid-IDE path")

    init_db()
    with get_connection() as conn:
        runs, cost = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(estimated_cost_usd),0) FROM a10_runs").fetchone()
        paired = conn.execute(
            "SELECT COUNT(*) FROM my_videos WHERE a10_run_id IS NOT NULL").fetchone()[0]
    user_cfg = load_user_config()
    return {
        "status": "READY" if all(c["ok"] for c in checks if c["check"] not in ("paid_api_path", "youtube_key", "mcp_bridge")) else "NEEDS_ATTENTION",
        "checks": checks,
        "niches_available": list_niches(),
        "active_niche": user_cfg.get("niche", "history"),
        "db_path": str(get_db_path()),
        "cost_report": {"recorded_runs": runs, "total_estimated_cost_usd": round(float(cost), 6),
                        "paired_outcomes_for_learning": paired,
                        "rubric_proposal_ready_at": 30},
    }
