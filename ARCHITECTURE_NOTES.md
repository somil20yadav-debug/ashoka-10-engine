# Ashoka-10 Engine (A10) — Architecture Notes (Step 0 Baseline)

> Baseline audit of `C:\Users\User\.gemini\antigravity\scratch\echoes-unsealed-council` prior to Phase 1–6 upgrades. All findings below are directly observed in the repository source, configs, and local SQLite files.

---

## 1. Repository Layout & Modules

### Active Core Package (`core/`)
| File | Responsibility | Status / Notes |
|---|---|---|
| `core/__init__.py` | Package version (`1.0.0`) | Minimal |
| `core/engine.py` | `MinistryAgent` & `Ashoka10Engine`: orchestrates pre-debate checks, 3-round council debate, parallel voting, hardcoded asset spec assembly, archiving, and SQLite logging | Main orchestrator |
| `core/cli.py` | CLI (`debate <proposal>`, `check <area> <content>`) | `debate` calls `Ashoka10Engine.run_debate`; `check` is a stub |
| `core/gateway.py` | `DirectModelGateway`: direct HTTP calls via `requests` to Gemini / Anthropic / OpenAI, with deterministic offline fallback `_autonomous_agent_inference` | Active gateway |
| `core/llm_gateway.py` | `FrontierLLMGateway`: LiteLLM wrapper with local fallback | **Dead code** (never imported; `litellm` is not installed locally) |
| `core/db.py` | SQLite WAL-mode DB initialization (`records/ashoka10.sqlite`) and schema creation | Runs `init_db()` at import time |
| `core/archiver.py` | `A10Archiver`: creates `records/YYYY-MM-DD_<title>/` with `.md`, `.json`, `.docx` (or `.txt`), and `ASSET_SPEC.txt` | `asset_spec` is omitted from `.docx` |
| `core/auth.py` | `verify_authorization(user_id)` using `A10_ACCESS_KEY` and `A10_AUTHORIZED_USERS` | Sovereign local bypass when no key is set |
| `core/youtube_recon.py` | `YouTubeCompetitorRecon`: queries YouTube Data API v3 (`search` + `videos`) for competitor views & saturation | Falls back to `_simulated_recon` when key/network missing |
| `core/linters/yellow_dollar.py` | `YellowDollarScanner`: regex scan for advertiser-unfriendly terms + safe substitutions | Instantiated and run on `proposal` only |
| `core/linters/cadence.py` | `RetentionCadenceAnalyzer`: WPM duration estimate, >7.5s danger-zone detection, cut-cue injection | Instantiated in `engine.py`, **never called** by `engine.py` |

### Interface, Config & Ad-Hoc Files
| File | Responsibility | Notes |
|---|---|---|
| `src/index.ts` | TypeScript MCP stdio server (`ashoka-10-engine`) exposing `a10_debate`, `a10_check`, `a10_post_mortem` | **Stub**: returns static formatted text; does not call Python engine or SQLite; `dist/index.js` is not built |
| `config/youtube_policy.json` | YPP Feb 1, 2027 thresholds (8,000h / 20M Shorts), `retention_cadence_rules` (145 WPM, 6.8s cut cue, 65% 30s retention), dual funnel settings | Partially read by `engine.py` (`policy_config` loaded, never actually referenced) |
| `run_a10_audit.py` | Ad-hoc script auditing an external `StickmanHybrid` VO script | Contains key mismatches with `cadence.py` output |
| `run_supreme_3part_debate.py`, `run_warhammer_noir_debate.py`, `run_topic_debate.py`, `run_silicon_noir_5part_debate.py` | Ad-hoc dossier writers for manual council outputs | Write to root `ashoka10.sqlite` with a different schema than `core/db.py` |
| `COUNCIL_PROTOCOL.md`, `SCORECARD.md`, `PROMPT_TEMPLATE.md`, `README.md` | Governance docs, 100-pt rubric, standalone LLM prompt | Contain threshold contradictions vs code |
| `requirements.txt`, `package.json`, `tsconfig.json`, `Dockerfile`, `docker-compose.yml`, `.env.example` | Dependency, container, and env specs | Dependency drift (`requests`/`pyyaml` missing from `requirements.txt`; `litellm`/`langgraph` unused) |

---

## 2. End-to-End Data Flow (`core/cli.py` -> `core/engine.py`)

1. **Startup:** Importing `core.db` immediately executes `init_db()`, creating `records/ashoka10.sqlite` (WAL mode) and seeding `ministry_reputation` if empty.
2. **Auth Check:** `Ashoka10Engine.run_debate(proposal, caller_id="owner")` calls `verify_authorization(caller_id)`.
3. **Pre-Debate Recon & Policy Scan:**
   - `YouTubeCompetitorRecon.analyze_topic_saturation(proposal)` queries YouTube Data API v3 (`search` + `videos`, top 5) or returns `_simulated_recon(proposal)` (`competitor_count=3`, `average_views=75000`, `saturation_level="MEDIUM"`).
   - `YellowDollarScanner.scan_text(proposal)` scans the proposal string (not a full script) for demonetization triggers.
4. **Round 1 — The Accusation Table (Sequential):**
   - Speakers in order: `["04", "10", "11", "02"]`.
   - Each calls `agent.speak("ROUND 1: THE ACCUSATION TABLE", proposal, current_context)` and appends `"\n{agent.name}: {statement}"` to `current_context`.
5. **Round 2 — Cross-Examination & Receipts (Sequential):**
   - Speakers in order: `["01", "10", "08", "05"]`.
   - Each calls `agent.speak("ROUND 2: CROSS-EXAMINATION & EVIDENCE", proposal, current_context)` and appends to `current_context`.
6. **Round 3 — The Voting Table (Concurrent):**
   - Voting subset (7 of 11 ministries): `["01", "03", "04", "05", "08", "10", "11"]` (Ministries `02`, `06`, `07`, `09` never vote).
   - Executed concurrently via `ThreadPoolExecutor(max_workers=7)` calling `agent.cast_vote(proposal, current_context)`.
7. **Scoring, Verdict & Packaging:**
   - `avg_score = int(total_score_sum / len(votes))` (unweighted mean of the 7 votes, each clamped to `[50, 100]`).
   - `status = "GREENLIT"` if `avg_score >= 80 and approvals >= 5`, else `"REVISE"` if `avg_score >= 70`, else `"REJECTED"`.
   - `scorecard["breakdown"]` distributes `avg_score` proportionally across the 7 rubric weights (`int(avg_score * weight_fraction)`).
   - `verdict["winning_angle"]` and `asset_spec` (Titles A/B, Thumbnail prompt, 60s Hook, Short #1, Short #2, Community Poll) are built from hardcoded f-string templates using `proposal`.
8. **Archive & Persist:**
   - `A10Archiver.archive_session(...)` writes `DEBATE_TRANSCRIPT.md`, `SCORECARD.json`, `PRODUCTION_DOSSIER.docx` (or `.txt`), and `ASSET_SPEC.txt` under `records/YYYY-MM-DD_<sanitized_title>/`.
   - `core/engine.py` inserts 1 row into `debates` and 7 rows into `ministry_votes` in `records/ashoka10.sqlite`.
9. **Confirmation Gate:** Returns transcript, status, score, archive path, and the mandatory Sovereign Confirmation Gate string:
   `"I am ready with all shot breakdowns, scene cues, and asset specifications. If you say YES, I will proceed."`

---

## 3. Agent Roster & Prompts

### Roster (`Ashoka10Engine.roster_meta` in `core/engine.py`)
| ID | Name | Mandate | R1 | R2 | R3 Vote |
|---|---|---|---|---|---|
| `01` | Historical Research | Accuracy, sources, historical credibility | - | Yes | Yes |
| `02` | Script & Narration | Storytelling, voice tags, emotional delivery | Yes | - | - |
| `03` | Marketing & Audience Psychology | Audience demand, curiosity, emotional connection | - | - | Yes |
| `04` | Titles & Thumbnails | Packaging, click appeal, visual promise | Yes | - | Yes |
| `05` | Retention & Editing | Scene duration, pacing, hooks, watch time | - | Yes | Yes |
| `06` | Production & Technology | Antigravity workflow, image generation, movement | - | - | - |
| `07` | Analytics & Growth | CTR, retention, subscribers, channel growth | - | - | - |
| `08` | Monetization & Finance | Production cost, efficiency, YPP sustainability | - | Yes | Yes |
| `09` | Brand & Community | Echoes Unsealed identity, BOMA, returning viewers | - | - | - |
| `10` | Competition & Innovation | Competitor standards, originality, stronger alternatives | Yes | Yes | Yes |
| `11` | Young Viewer | Understandability, excitement, boredom, recommendation potential | Yes | - | Yes |

### Prompt Templates (`MinistryAgent` in `core/engine.py`)
- **System prompt:**
  - Identifies the agent as `Ministry {id}: {name} of the Ashoka-10 Council for the history channel 'Echoes Unsealed'`.
  - Sets `Your Mandatory Judging Focus: {mandate}`.
  - Enforces adversarial doctrine: *"Do NOT be polite. Attack weaknesses, demand evidence, expose boring elements, and enforce ruthless standards for YouTube monetization."*
- **`speak()` prompt:** Passes `Topic on the Table`, `Meeting Phase`, `Preceding Context & Arguments`, and requests a 2–3 sentence statement strictly representing the ministry's mandate.
- **`cast_vote()` prompt:** Passes `Topic`, `Full 3-Round Debate Summary`, and requests raw JSON: `{"verdict": "APPROVE"|"REJECT"|"REVISE", "evidence": "string", "risk": "string", "score": 0-100}` (`max_tokens=200`).
- **Prompt gap:** Prompts currently receive almost no structured real data (only a 1-line summary of saturation level and policy status in R1, and nothing enforcing evidence citations for Ministry 11 or data scoping per ministry). `PROMPT_TEMPLATE.md` also documents a standalone single-LLM prompt that is separate from `core/engine.py`.

---

## 4. Scoring & Verdict Logic

### Documented Rubric (`SCORECARD.md`)
7 dimensions totaling 100 points:
- Audience Demand & Curiosity (`20`), Opening Hook & Story Arc (`15`), Historical Credibility (`15`), Title & Thumbnail Potential (`15`), Viewer Retention Potential (`15`), Production Feasibility (`10`), Monetization & Advertiser Safety (`10`).
- Documented thresholds: `85–100` Direct Greenlight, `70–84` Conditional Revise, `<70` Rejected.

### Actual Code Logic (`core/engine.py`)
- **No independent dimension scoring:** Each of the 7 voting ministries emits a single `score` clamped to `[50, 100]`.
- **Unweighted mean:** `avg_score = int(total_score_sum / len(votes))`. `ministry_reputation.weight_multiplier` is never read.
- **Synthetic breakdown:** Each dimension's `score` in `scorecard["breakdown"]` is computed as `int(avg_score * (weight / 100))`, so all dimensions scale identically and integer truncation causes the breakdown sum to be lower than `total_score`.
- **Verdict contradiction:** `core/engine.py` uses `avg_score >= 80 and approvals >= 5` -> `GREENLIT`, `avg_score >= 70` -> `REVISE`, else `REJECTED` (conflicts with `SCORECARD.md`'s `85` threshold).

---

## 5. Gateway & External Integrations

- **`DirectModelGateway` (`core/gateway.py`):**
  - Checks env vars in fixed priority order: `GEMINI_API_KEY` -> `ANTHROPIC_API_KEY` -> `OPENAI_API_KEY`.
  - Uses hardcoded endpoints/models (`gemini-2.0-flash`, `claude-3-7-sonnet-20250219`, `gpt-4o`), ignoring `DEFAULT_FRONTIER_MODEL` from `.env.example`.
  - `timeout=25`, **no retries/backoff**, **no response caching**, **no token/cost tracking**, **no `load_dotenv()` call**.
  - On non-200 HTTP response or exception, prints a message (for exceptions) or silently falls through to the next provider / `_autonomous_agent_inference`. Missing keys or quota errors are indistinguishable from offline fallback.
- **`YouTubeCompetitorRecon` (`core/youtube_recon.py`):**
  - Calls `load_dotenv()` at import time.
  - Queries YouTube Data API v3 `search` (`maxResults=5`) and `videos` (`statistics,snippet`).
  - Hardcoded saturation thresholds: `>500,000` avg views = `HIGH`, `>80,000` = `MEDIUM`, else `LOW`.
  - On missing API key, HTTP error, or exception, returns `_simulated_recon` (hardcoded `competitor_count=3`, `average_views=75000`, `saturation_level="MEDIUM"`).

---

## 6. Database Schema

### Primary Engine DB: `records/ashoka10.sqlite` (managed by `core/db.py`, WAL mode)
Current row counts: `debates` (24), `ministry_votes` (168), `ministry_reputation` (11), `scorecards` (0), `post_mortems` (0).

- **`debates`**: `id` (PK), `topic`, `created_at`, `status`, `total_score`, `winning_angle`, `archive_folder`
- **`ministry_votes`**: `id` (PK), `debate_id` (FK), `ministry_id`, `ministry_name`, `round_num`, `verdict`, `evidence`, `fatal_risk`, `alternative`
- **`scorecards`**: `id` (PK), `debate_id` (FK), `dimension`, `weight`, `awarded` *(unused)*
- **`post_mortems`**: `id` (PK), `debate_id` (FK), `uploaded_date`, `ctr_actual`, `avd_actual_seconds`, `retention_30s_actual`, `performance_tier` *(unused)*
- **`ministry_reputation`**: `ministry_id` (PK), `ministry_name`, `weight_multiplier` (1.0 except Ministry 11 = 1.2), `correct_predictions`, `false_predictions` *(unused)*

### Legacy / Ad-Hoc DB: `ashoka10.sqlite` (repo root, 5 rows)
Written directly by `run_supreme_3part_debate.py`, `run_warhammer_noir_debate.py`, `run_topic_debate.py`, `run_silicon_noir_5part_debate.py`:
- **`debates`**: `session_id` (TEXT PK), `timestamp`, `topic`, `winning_candidate`, `score` (REAL), `status`, `dossier_path` — **schema is incompatible with `core/db.py`**.

---

## 7. Known Bugs, Dead Code & Gaps

1. **Split & incompatible SQLite databases:** Root `ashoka10.sqlite` vs `records/ashoka10.sqlite` with conflicting `debates` columns.
2. **Offline vote regex & fallback bug (`core/gateway.py` + `core/engine.py`):**
   - `_autonomous_agent_inference` checks `"ROUND 3" in user_prompt or "VOTE" in user_prompt` (case-sensitive), while `cast_vote()` sends `"final binding vote"` (lowercase) and `current_context` lacks `"ROUND 1"`/`"ROUND 2"`. It accidentally falls into the `else:` branch.
   - In `MinistryAgent.cast_vote()`, the JSON fallback regex `re.search(r"(\d{2,3})", raw_output)` matches the *first* 2–3 digit number anywhere in the text (e.g., `"80%"` in `"bypasses 80% of competitor overlap ... Score: 88"`), capturing `80` instead of `88`.
3. **Verdict & rubric contradictions:** `SCORECARD.md` greenlights at `85`, `core/engine.py` greenlights at `80 and approvals >= 5`; `config/youtube_policy.json` sets `max_seconds_without_cut_cue: 6.8`, `core/linters/cadence.py` hardcodes `7.5`, and docs state `7` seconds.
4. **Stubbed CLI & MCP interfaces:**
   - `core/cli.py` `check` subcommand prints a hardcoded `"Analysis Complete"` message without running linters, cadence, or engine logic.
   - `src/index.ts` MCP tools (`a10_debate`, `a10_check`, `a10_post_mortem`) return canned text without invoking Python or writing to SQLite; `dist/` is not compiled.
5. **Broken `run_a10_audit.py`:** References `cad_res.get('word_count')` and `cad_res.get('estimated_duration_sec')`, whereas `RetentionCadenceAnalyzer.analyze_script()` returns `total_word_count` and `estimated_duration_formatted`, causing duration to always print `0.00s`.
6. **Linter & Cadence bugs:**
   - `YellowDollarScanner.scan_text()` runs `re.sub` inside the per-match loop and lacks replacement entries for base/inflected pattern matches (e.g. `"slaughter"` falls back to `[REVISE: slaughter]`).
   - `RetentionCadenceAnalyzer.analyze_script()` resets `accumulated_words = 0` at each cut cue, so `[CUE @ Xs]` outputs interval seconds since the previous cue rather than cumulative timestamps.
7. **Unused / disconnected components:**
   - `core/llm_gateway.py` is dead code (`litellm` not installed).
   - `self.cadence_analyzer` and `self.policy_config` in `Ashoka10Engine` are initialized and unused.
   - `scorecards`, `post_mortems`, and `ministry_reputation` DB tables are never populated/read during runs.
   - `A10Archiver._generate_word_doc()` accepts `asset_spec` but never writes it into `PRODUCTION_DOSSIER.docx`.
   - `A10_ARCHIVE_DIR` and `DEFAULT_FRONTIER_MODEL` in `.env.example` are ignored by `core/`.
8. **Env & packaging gaps:**
   - `core/gateway.py` and `core/engine.py` do not call `load_dotenv()`.
   - `requirements.txt` omits `requests` and `pyyaml`, includes unused packages (`langgraph`, `langchain-core`, `litellm`, `textstat`, `sqlmodel`, `GitPython`), and has no `pyproject.toml`/`setup.py`.
   - `Dockerfile` does not copy `config/`.
   - `core/engine.py` prints emojis directly to stdout without encoding guards (risk of `UnicodeEncodeError` on Windows CP1252 terminals).
9. **Simulated/fabricated outputs in offline/template mode:**
   - `YouTubeCompetitorRecon._simulated_recon()` returns fabricated numbers (`competitor_count=3`, `average_views=75000`) labeled `"MEDIUM"` instead of `"insufficient data"`.
   - `engine.py` returns hardcoded template strings for `winning_angle` and `asset_spec` rather than debate-derived outputs.
