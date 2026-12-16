# The Ashoka-10 Engine (A10)

### *Evidence-Based Adversarial Planning & Evaluation Engine for YouTube Documentaries*

---

## 1. What A10 Actually Does

The **Ashoka-10 Engine (A10)** helps answer one question before video production begins: **"Should I make this video, and will it work?"**

* **Evidence First:** Collects competitor videos via YouTube Data API v3 into SQLite (`competitor_videos`), computes `channel_median_views` and `outlier_ratio = views / channel_median_views`, detects outliers, mines title patterns and repeated viewer questions, and checks saturation vs demand. When live data is missing, A10 reports `"insufficient data"` with `sample_size` rather than fabricating numbers.
* **Adversarial Council (11 Ministries):** Runs a 3-round Emergency Meeting (`full`, `5_ministry`, or `single_prompt` baseline). Each ministry receives only its configured JSON evidence slice (`config/settings.yaml`), and the **Young Viewer (`11`)** red-team must cite evidence for criticisms (uncited statements are tagged `"opinion"` and weighted lower at `0.5` vs `1.0`).
* **Single-Source Rubric (`config/rubric.yaml`):** Evaluates proposals on a 100-point rubric (`GREENLIT` >= 85 with >= 5 approvals, `REVISE` >= 70, `REJECTED` < 70), storing `rubric_version`, tokens, and estimated USD cost per run.
* **Sovereign Confirmation Gate:** A10 **never** renders video or generates external media assets. It exports a summary-first dossier and waits for explicit creator `YES` (`a10 confirm <dossier_dir> --yes`) before writing `PRODUCTION_HANDOFF.json`.

---

## 2. Quickstart & Packaging

```bash
pip install -e .
a10 setup
a10 demo
```

* `pip install -e .` installs the `a10` CLI (`pyproject.toml`).
* `a10 setup` copies `.env.example` to `.env` if missing, validates `config/*.yaml`, initializes `records/ashoka10.sqlite` (WAL mode) and cache directories, and reports detected API keys.
* `a10 demo` runs a full offline debate with **zero API keys** using the deterministic fallback gateway.

---

## 3. CLI Commands

| Command | Description |
|---|---|
| `a10 setup` | One-command workspace setup (`.env`, config validation, SQLite/dirs). |
| `a10 demo [--proposal "..."]` | Offline end-to-end demo requiring no API keys. |
| `a10 debate "<Proposal>" [--mode full\|5_ministry\|single_prompt] [--offline] [--script-file path]` | Runs evaluation (`--single-prompt` and `--five-ministry` shortcuts supported), archives summary-first dossiers (`.md`, `.docx`, `.json`, `ASSET_SPEC.txt`), and logs to SQLite. |
| `a10 check <AREA> "<Content>" [--script-file path] [--offline]` | Targeted audit (`TOPIC`, `SCRIPT`, `TITLE`, `THUMBNAIL`, `PRODUCTION`, `MONETIZATION`, `FULL`) with scoped evidence and linters. |
| `a10 discover --niche "<Niche>" [--offline] [--limit 10]` | Finds high-outlier, low-saturation topic gaps backed by `competitor_videos` evidence. |
| `a10 confirm <dossier_dir> --yes` | Enforces the Sovereign Gate (`YES` required) and writes `PRODUCTION_HANDOFF.json`. |
| `a10 import-csv <csv_path> [--run-id N]` | Imports YouTube Studio CSV exports into `my_videos` linked to `a10_runs`. |
| `a10 post-mortem [--video-id ID]` | Compares predicted A10 score against real Studio outcomes. |
| `a10 correlation [--metric outcome_score\|views\|ctr_percent\|...]` | Spearman correlation between predicted score and real outcomes (`insufficient data` under `n=30`). |
| `a10 recalibrate [--approve-id ID --yes]` | Proposes a new rubric version from empirical data (`n >= 30`); never auto-applies without `YES`. |
| `a10 eval [--run-missing] [--offline] [--metric ...]` | Backtest & ablation (`full` vs `5_ministry` vs `single_prompt`) against real outcomes and cost. |

---

## 4. Honest Heuristics & Current Limitations

* **Rule-of-Thumb Heuristics:**
  * Narration pacing (`145 WPM` default, `135–155` target, `7.5s` cut limit, `15s` scene limit in `core/linters/cadence.py`) is a rule of thumb, not an empirical guarantee.
  * The Yellow Dollar scanner (`core/linters/yellow_dollar.py`) is a configurable keyword/regex pre-screen, not an official YouTube monetization decision.
  * `outcome_score` benchmarks in `config/settings.yaml` are configurable reference targets; raw Studio metrics are always preserved and testable via `--metric`.
* **MCP Server (`src/index.ts`):** The TypeScript MCP server exposes `a10_debate`, `a10_check`, and `a10_post_mortem` tool schemas over stdio, currently returning acknowledgement text rather than invoking the Python engine directly.
* **Multi-User Columns (No Auth Yet):** Core tables include additive `workspace_id` (`default`) and `user_id` (`owner`) columns; full authentication/access control is not implemented yet.

---

## 5. Observed `a10 eval` Baseline Result

Running `python -m core.cli eval` against the current local database (`records/ashoka10.sqlite`) produced:

```json
{
  "metric": "outcome_score",
  "min_required_sample_size": 30,
  "ablation": {
    "full": { "status": "insufficient data", "sample_size": 0 },
    "5_ministry": { "status": "insufficient data", "sample_size": 0 },
    "single_prompt": { "status": "insufficient data", "sample_size": 0 }
  },
  "recommendation": {
    "decision": "INSUFFICIENT_DATA",
    "recommended_mode": null,
    "reason": "Cannot recommend from numbers yet: modes ['full', '5_ministry', 'single_prompt'] have fewer than n=30 paired outcomes (sample_sizes={'full': 0, '5_ministry': 0, 'single_prompt': 0})."
  }
}
```

Until at least `n=30` linked videos with real YouTube Studio outcomes are imported via `a10 import-csv`, A10 explicitly reports `INSUFFICIENT_DATA` (or `NO_SIGNAL` if `n >= 30` yields no significant correlation).

---

## 6. Repository Structure

```text
echoes-unsealed-council/
├── config/
│   ├── rubric.yaml        # Single source of truth for 100-pt rubric & verdicts
│   ├── settings.yaml      # Linters, cadence, recon, gateway, council, discover & learning settings
│   ├── channels.yaml      # Channel identity & competitor reference list
│   └── youtube_policy.json
├── core/
│   ├── archiver.py        # Summary-first .md, .docx, .json, and ASSET_SPEC.txt exporter
│   ├── auth.py            # Sovereign local mode / optional access check
│   ├── cache.py           # Thread-safe TTL disk cache
│   ├── cli.py             # `a10` CLI entrypoint
│   ├── config.py          # Config & env path resolver
│   ├── db.py              # SQLite WAL schema & additive migrations
│   ├── discover.py        # Topic gap discovery (`a10 discover`)
│   ├── engine.py          # 3-round council, 5-ministry mode & single-prompt baseline
│   ├── eval.py            # Backtest & ablation evaluator (`a10 eval`)
│   ├── evidence.py        # Outliers, title patterns, saturation vs demand, comment mining, citations
│   ├── gateway.py         # Multi-model gateway with retries, backoff, caching & token/cost tracking
│   ├── handoff.py         # YES-gated PRODUCTION_HANDOFF.json writer
│   ├── learning.py        # Studio CSV importer, post-mortem, Spearman correlation & recalibration
│   ├── youtube_recon.py   # YouTube Data API v3 collector
│   └── linters/           # Cadence/scene pacing analyzer & Yellow Dollar scanner
├── tests/                 # pytest suite (42 tests)
├── records/               # Archived debate transcripts, scorecards, dossiers & PRODUCTION_HANDOFF.json
├── src/index.ts           # TypeScript MCP server
├── pyproject.toml         # pip-installable package & `a10` script
├── Dockerfile / docker-compose.yml
├── .env.example
├── COUNCIL_PROTOCOL.md
├── SCORECARD.md
└── ARCHITECTURE_NOTES.md
```

---

## 7. Testing & Verification

```bash
pytest -q
```

* Runs unit and integration coverage across linters, cadence/scene pacing, scoring/verdicts, gateway fallback & caching, SQLite WAL & migrations, evidence layer, discovery, handoff, learning loop, and ablation evaluation (`42 passed`).
