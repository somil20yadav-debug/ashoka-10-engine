# Ashoka-10 Engine (A10)

**Evidence-based adversarial planning & evaluation for YouTube videos** —
it answers one question before production begins:
*"Should I make this video, and will it work?"*

![Version](https://img.shields.io/badge/version-1.5.0-blue)
![Tests](https://img.shields.io/badge/tests-95%20passing-brightgreen)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Licence](https://img.shields.io/badge/licence-proprietary-lightgrey)

## Install in one line

**Linux / macOS:**

```bash
curl -fsSL https://raw.githubusercontent.com/somil20yadav-debug/ashoka-10-engine/main/install.sh | bash
```

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/somil20yadav-debug/ashoka-10-engine/main/install.ps1 | iex
```

That clones the repo, creates a local `.venv`, installs A10 into it, and
runs `a10 doctor`. Nothing is installed globally. Needs Git and
Python 3.10+. **To update later, run the same line again** — it pulls the
latest code and reinstalls. Prefer not to pipe a script? Clone the repo
and run `./install.sh` (or `install.bat` on Windows) instead;
`install.sh --dry-run` shows every step first.

![A10 demo: the full English menu](assets/demo.svg)

*Real output: `a10 menu`, then a 37-second Short script written from the
topic — 88 words, ~38s, 4 scenes, character and dialogue included.*

## Quick start

```bash
cd ashoka-10-engine
.venv/bin/a10 demo      # offline demo, no API key needed
.venv/bin/a10 wizard    # write a script, one question at a time
```

On Windows use `.venv\Scripts\a10.exe` instead of `.venv/bin/a10`.

**Used in production:** A10 is the topic and script engine behind the
[ECHOES UNSEALED](https://www.youtube.com/@EchoesUnsealedOfficial) YouTube
channel — its long-video and Shorts topics and scripts come from A10.
Its companion [Matchsticks](https://github.com/somil20yadav-debug/matchsticks)
turns A10 packs into rendered videos.

---

## Why A10 Exists

Most creators guess topics and scripts on gut feel. **A10** puts **real data first** and uses an **adversarial 11-ministry council** to stress-test, score, and package documentary concepts — while enforcing a **Sovereign Confirmation Gate** (`YES` required) before any downstream production pipeline runs.

```mermaid
flowchart LR
    A["YouTube Data API v3\n(competitor_videos)"] --> B["Evidence Engine\nOutliers · Title Patterns · Saturation · Comments"]
    B --> C["Scoped JSON Slices\n(per Ministry)"]
    C --> D["3-Round Council\nfull (11) | 5_ministry | single_prompt"]
    D --> E["Single-Source Rubric\nconfig/rubric.yaml (100 pts)"]
    E --> F{"Sovereign Gate\na10 confirm --yes"}
    F -->|YES| G["PRODUCTION_HANDOFF.json\n+ Summary-First Dossier"]
    G --> H["YouTube Studio CSV\na10 import-csv -> post-mortem -> eval"]
```

---

## Core Capabilities

* **Evidence Layer (`core/evidence.py`, `core/youtube_recon.py`):** Collects competitor videos into SQLite (`competitor_videos`), computes `channel_median_views` and `outlier_ratio = views / channel_median_views`, mines winning title patterns & repeated viewer questions, and checks saturation vs. demand. Missing data is reported honestly as `"insufficient data"` with `sample_size`.
* **Adversarial Council (`core/engine.py`):** Runs a 3-round Emergency Meeting in `full` (11 ministries), `5_ministry`, or `single_prompt` baseline mode. Each ministry sees only its configured JSON evidence slice (`config/settings.yaml`), and **Ministry 11 (Young Viewer)** must cite evidence for criticisms (uncited claims are tagged `"opinion"` and weighted at `0.5` vs `1.0`).
* **Single-Source Rubric (`config/rubric.yaml`):** 100-point scoring (`GREENLIT` ≥ 85 with ≥ 5 approvals, `REVISE` ≥ 70, `REJECTED` < 70), storing `rubric_version`, token usage, and estimated USD cost on every run.
* **Resilient Multi-Model Gateway (`core/gateway.py`, `core/cache.py`):** Retries with exponential backoff, timeouts, TTL disk response caching, and a deterministic offline fallback when no API key is configured.
* **Topic Discovery & Pacing (`core/discover.py`, `core/linters/`):** `a10 discover --niche "..."` surfaces high-outlier, low-saturation topic gaps; `cadence.py` produces per-scene pacing reports with split suggestions; `yellow_dollar.py` pre-screens demonetization risk.
* **Summary-First Dossiers & Handoff (`core/archiver.py`, `core/handoff.py`):** Exports Markdown, `.docx`, `SCORECARD.json`, and `ASSET_SPEC.txt` leading with a 1-page verdict + top 3 evidence points + risks. A10 **never** renders video; `a10 confirm <dossier_dir> --yes` writes `PRODUCTION_HANDOFF.json`.
* **Outcome Learning (`core/outcomes.py`):** Real results are recorded per format — Long and Shorts never mix. `a10 lessons` compares the top and bottom third by views and names the title/hook shapes that separate them; the writer then opens with a winning shape and flags a topic too close to a dead video instead of repeating the mistake. Competitor lessons cover stickman, lifestyle, finance, charisma, story and history niches. Views are public data; retention/CTR are Studio-only and are never claimed from the public API.
* **Closed Learning Loop & Ablation (`core/learning.py`, `core/eval.py`):** Imports YouTube Studio CSVs (`my_videos` linked to `a10_runs`), generates per-video post-mortems, computes Spearman correlation (`insufficient data` under `n=30`), proposes `YES`-gated rubric recalibrations, and runs `a10 eval` ablations across `full`, `5_ministry`, and `single_prompt`.

---

## Manual install (without the one-liner)

```bash
git clone https://github.com/somil20yadav-debug/ashoka-10-engine.git
cd ashoka-10-engine
pip install -e .
a10 setup
a10 demo
```

* `pip install -e .` installs the `a10` CLI via `pyproject.toml`.
* `a10 setup` creates `.env` from `.env.example` if missing, validates `config/*.yaml`, initializes `records/ashoka10.sqlite` (WAL mode), and reports detected API keys.
* `a10 demo` runs a complete offline council debate with **zero API keys** using the deterministic fallback gateway.

---

## CLI Reference

| Command | Purpose |
|---|---|
| `a10 menu` | Everything A10 can do, on one screen. |
| `a10 wizard` | Interactive script writer — one question at a time (format, length, characters, dialogue/narration, language). |
| `a10 story "<topic>" --write [--minutes 5 \| --seconds 37]` | Write a script from the topic at the exact length asked; without `--write`, plan/audit storytelling devices. |
| `a10 pack "<topic>"` | Production pack for Matchsticks (scenes, titles, thumbnail spec, style lock). |
| `a10 doctor` | Plain-language health check: config, keys (set/not set), offline path, cost report. |
| `a10 setup` | One-command workspace setup (`.env`, config validation, SQLite WAL & dirs). |
| `a10 demo [--proposal "..."]` | Offline end-to-end demo requiring no API keys. |
| `a10 debate "<Proposal>" [--mode full\|5_ministry\|single_prompt] [--offline] [--script-file path]` | Runs evaluation (`--single-prompt` & `--five-ministry` shortcuts supported), exports dossiers, and logs to SQLite. |
| `a10 check <AREA> "<Content>" [--script-file path] [--offline]` | Targeted audit (`TOPIC`, `SCRIPT`, `TITLE`, `THUMBNAIL`, `PRODUCTION`, `MONETIZATION`, `FULL`) with linters & scoped evidence. |
| `a10 discover --niche "<Niche>" [--offline] [--limit 10] [--include-modifiers]` | Finds high-outlier, low-saturation topic gaps backed by `competitor_videos`; searches the clean niche, filters Shorts and off-topic titles. |
| `a10 confirm <dossier_dir> --yes` | Enforces the Sovereign Gate (`YES` required) and writes `PRODUCTION_HANDOFF.json`. |
| `a10 import-csv <csv_path> [--run-id N]` | Imports YouTube Studio CSV exports into `my_videos` linked to `a10_runs`. |
| `a10 post-mortem [--video-id ID]` | Compares predicted A10 score against real Studio outcomes. |
| `a10 correlation [--metric outcome_score\|views\|ctr_percent\|...]` | Spearman correlation of score vs. real outcomes (`insufficient data` under `n=30`). |
| `a10 recalibrate [--approve-id ID --yes]` | Proposes a new rubric version from empirical data (`n >= 30`); never auto-applies without `YES`. |
| `a10 eval [--run-missing] [--offline] [--metric ...]` | Backtest & ablation (`full` vs `5_ministry` vs `single_prompt`) against real outcomes and cost. |
| `a10 record-result "<title>" --views N [--format shorts] [--duration 45]` | Record a real result; Long and Shorts are learned separately. |
| `a10 import-outcomes <file.json> [...]` | Import channel video JSON (title/views/secs) into the learning loop; re-import updates views. |
| `a10 lessons [--format shorts] [--competitors]` | What won and what died, from your outcomes or collected competitor videos. |
| `a10 backup [--to folder]` | Back up database + config (never keys). |

---

## Test Suite (`pytest`) — 95 Passing Tests

Run the full verification suite:

```bash
pytest -q
```

| Test File | Coverage |
|---|---|
| `tests/conftest.py` | Shared fixtures & isolated temporary SQLite WAL databases |
| `tests/test_cadence.py` | Narration WPM, scene pacing, and split-point suggestions |
| `tests/test_yellow_dollar.py` | Yellow Dollar policy risk scanner |
| `tests/test_scoring_and_verdicts.py` | 100-point rubric & `GREENLIT` / `REVISE` / `REJECTED` verdicts |
| `tests/test_gateway.py` | Retries, backoff, TTL caching, token/cost tracking & offline fallback |
| `tests/test_db.py` | SQLite WAL schema, `competitor_videos`, `my_videos`, `a10_runs` & migrations |
| `tests/test_evidence.py` | Outlier ratios, title mining, saturation & Young Viewer citation weighting |
| `tests/test_phase3_daily_use.py` | `a10 discover`, scene pacing, summary-first dossier & `YES` handoff |
| `tests/test_phase4_learning.py` | Studio CSV import, post-mortem, Spearman correlation & recalibration |
| `tests/test_phase5_eval.py` | `a10 eval` backtest & `full` vs `5_ministry` vs `single_prompt` ablation |
| `tests/test_phase6_packaging.py` | Additive multi-user columns (`workspace_id`, `user_id`) & `a10 setup` |
| `tests/test_cli_and_demo.py` | End-to-end CLI & zero-key `a10 demo` execution |
| `tests/test_monster_pack.py` | Menu, niche profiles, production pack, queue, doctor (v1.1.0) |
| `tests/test_production_pack_v12.py` | Matchsticks pack contract, visual prompts, POV titles, YouTube bridge (v1.2.0) |
| `tests/test_discover_v13.py` / `test_scene_grouping_v13.py` / `test_hook_packaging_v13.py` | Clean discover queries, sentence→scene grouping, hook scoring, tags/thumbnail (v1.3.0) |
| `tests/test_storytelling_v14.py` | BORE+4S format, 19-device map, script writer, audit (v1.4.0) |
| `tests/test_writer_menu_v15.py` | Topic-driven writer, exact length fit, modes/languages, wizard flow (v1.5.0) |

---

## Honest Heuristics & Current Limitations

* **Rule-of-Thumb Heuristics:** Narration pacing (`145 WPM` default, `135–155` target, `7.5s` cut limit, `15s` scene limit in `core/linters/cadence.py`) and the Yellow Dollar scanner (`core/linters/yellow_dollar.py`) are rules of thumb, not YouTube policy or retention guarantees.
* **Observed `a10 eval` Baseline:** With `n=0` paired Studio outcomes in the default local DB, `a10 eval` honestly reports `INSUFFICIENT_DATA` (`min_required_sample_size: 30`) rather than fabricating a recommendation.
* **MCP Server (`src/index.ts`):** Exposes `a10_debate`, `a10_check`, `a10_pack`, and `a10_post_mortem` over stdio and invokes the Python engine via `a10 mcp-call`. The TypeScript side is not compile-tested in CI.
* **Multi-User Columns:** Core tables include additive `workspace_id` (`default`) and `user_id` (`owner`) columns; full authentication is not yet implemented.

---

## Architecture

One file, one job. [ARCHITECTURE.md](ARCHITECTURE.md) is the map: where
things live, where a new niche/device/command goes, and which file to open
when something breaks.

## Repository Structure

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
├── tests/                 # 95-test pytest suite
├── assets/demo.svg        # Real terminal output, shown at the top of this README
├── install.sh / install.ps1 / install.bat   # One-line installers (Linux/macOS, Windows)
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

## Monster Batch (v1.1.0) — Menu, Niches, Production Pack

Run `a10 menu` (or just `a10`) to see everything A10 can do. New in v1.1.0:

* **Niche profiles (`config/niches.yaml`):** ministry roles stay generic (hook, evidence, audience, money, risk); the niche changes their questions. Profiles: `history` (original, unchanged), `stickman`, `finance`, `tech`, `general`. Use `a10 debate "<topic>" --niche stickman --format shorts`.
* **Production pack (`a10 pack "<topic>"`):** versioned scene format (camera movement, caption, seconds), **style lock** from a reference image / character sheet repeated in every scene prompt, **two-image motion** (before/after stills — no video clips, motion from camera + image change), Shorts/long hook scoring (heuristic, labelled), 3–5 part series planner, and a 3-title / 3-thumbnail pack with mobile-readability checks. Every debate also writes `PRODUCTION_PACK.json`, and `PRODUCTION_HANDOFF.json` is now schema `2.0` carrying the pack for downstream tools such as Matchsticks.
* **Weekly queue (`a10 queue add|list|plan`):** duplicate topics (already queued, debated, or published) are blocked with a reason.
* **Easy result loop (`a10 record-result "<title>" --views N`):** record real views without a CSV; at 30 paired outcomes `a10 recalibrate` can propose a rubric update (still YES-gated, never auto-applied).
* **Data refresh (`a10 refresh --niche "..."`):** force-refresh competitor data, bypassing the TTL cache that normally saves API quota.
* **Doctor + one config (`a10 doctor`, `config/a10.yaml`):** plain-language health check for the paid-API, paid-IDE (MCP) and offline paths, plus a recorded cost report. Channel/niche/style defaults live in `config/a10.yaml`.
* **MCP runs the real engine:** `src/index.ts` shells out to `a10 mcp-call <tool> <json>` (`a10_debate`, `a10_check`, `a10_pack`, `a10_post_mortem`) and returns the engine's JSON — no more acknowledgement-only replies. Set `A10_PYTHON` / `A10_REPO` if needed.
* **Demo pack:** `examples/demo_production_pack.json` is a real generated pack you can inspect without running anything.
* **Tests:** 56 offline tests (`python -m pytest tests -q`), including `tests/test_monster_pack.py`. CI workflow is in `.github/workflows/ci.yml`.

---

## Production Fixes (v1.2.0) — Pack, Prompts, Titles, YouTube Bridge

Learned from the first full production video, where the A10 pack needed a
hand-written adapter before Matchsticks would import it:

* **The pack imports directly into Matchsticks.** `a10 pack` now emits a
  valid `matchsticks-pack` v1 at the top level (`format`, `version`,
  `title`, `tags`, `thumbnail_ideas`, `thumbnail_spec`, `style`, and scenes
  with `text` / `duration` / `camera` / `mood`), while the A10 schema 2.0
  fields (`schema_version`, `video_format`, `caption`, `seconds`,
  `packaging`, `series`) ride along for backward compatibility. Matchsticks
  also still accepts legacy schema-2.0 packs. No adapter step.
* **Image prompts are visual, not caption copies.** Each scene prompt is
  built as setting + character action + emotion + camera shot + style lock.
  The narration line itself is deliberately not pasted into the prompt.
* **POV-story titles and honest hook scoring.** A topic like
  `POV: Your Boss Mocks Your Old Car — You Own the Building` produces
  POV-pattern title candidates (the creator's title stays first), and the
  hook scorer credits second person, concrete stakes and a promised
  reversal, penalises meta intros, and caps at 95 — it is a labelled
  heuristic, not a CTR prediction.
* **YouTube data without a raw key in `.env`.** Besides `YOUTUBE_API_KEY`,
  A10 can fetch through an external helper command that holds the key in
  secure storage: set `A10_YOUTUBE_HELPER_CMD` to a command that takes
  `<endpoint> --param KEY=VALUE` and prints YouTube API JSON. The key never
  enters A10, the repo, or logs. Set it to `off` to disable the bridge
  (offline tests do this). With neither key nor helper, A10 still reports
  `INSUFFICIENT_DATA` honestly and never fabricates metrics.
* **Thumbnail rule:** every pack carries a `thumbnail_spec` — the thumbnail
  is generated separately (`exports/thumbnail.jpg`, 1280x720), never cut
  from a video frame.
* **Tests:** 56 offline tests, including `tests/test_production_pack_v12.py`
  (pack contract, visual prompts, POV titles, bridge with a fake helper).
  The bridge was also live-verified against the real YouTube API on
  2026-12-21 (`LIVE_YOUTUBE_API_VERIFIED`, real views/outlier ratios).

---

## Production Fixes (v1.3.0) — Discover, Scene Grouping, Hook, Packaging

Learned from real production runs, where discover came back empty, a pack
had ~199 sentence-scenes, a strong POV hook scored in the 40s, and tags /
thumbnail prompts were generic filler:

* **Discover searches the clean niche.** Angle modifiers
  (`untold` / `mystery` / `collapse` / `declassified`) are no longer glued
  onto the search query — that polluted results with irrelevant Shorts.
  They are returned separately as `angle_suggestions` and only join the
  query with `a10 discover --include-modifiers` (or
  `discover.use_angle_modifiers_in_queries: true`). Collected videos are
  filtered before gap maths: Shorts / sub-minute durations
  (`discover.min_duration_seconds`, default 61) and titles that fail a
  relevance check against the niche topic are dropped, with the drop
  counts reported as `filtered_out` next to `raw_sample_size`. Legacy rows
  collected under modifier-polluted keywords cluster under the clean topic.
* **Sentences group into main scenes.** A script sentence is not a scene:
  consecutive sentences are grouped into word-balanced main scenes
  (~40 words each for long form), so a 199-sentence script packs into
  roughly 47 scenes instead of 199. Override with `a10 pack --scenes N`
  or `target_scenes=` in `build_production_pack` / `build_scenes`. Every
  sentence survives exactly once, in order (`sentences` / `sentence_count`
  per scene; `scene_count` / `sentence_count` on the pack), scene duration
  is the honest narration time with no artificial cap, and the pack still
  imports directly into Matchsticks with no adapter — verified by a
  cross-repo test that runs Matchsticks' own `import_pack` (read-only;
  skipped if the Matchsticks repo is not beside A10, or set
  `MATCHSTICKS_PATH`).
* **Hook scoring sees the POV pattern.** The heuristic now credits the POV
  pattern, second person, concrete stakes, conflict/humiliation, a
  curiosity gap ("nobody knew", "already yours", setup—reversal structure),
  and specific numbers/names, and penalises vague or meta openings. Strong
  POV hooks score in the 80s, weak openings under 30, and the cap stays at
  95 — it is still a labelled rule of thumb, not a CTR prediction.
* **Topic-specific tags and thumbnail prompts.** Tags come from the topic's
  own setup/reversal clauses, stake nouns and key phrases (plus one
  qualified format tag); bare `documentary` / `mystery` filler is never
  emitted. The thumbnail prompt names the character, emotion, setting and
  contrast, and the exact big 2–3 overlay words taken from the reversal
  (e.g. `YOU OWN IT`), exposed as `thumbnail_spec.overlay_text` — no
  template with the topic pasted in.
* **Tests:** 73 offline tests, including `tests/test_discover_v13.py`
  (clean queries, Shorts/relevance filtering on mock data),
  `tests/test_scene_grouping_v13.py` (199 sentences → ~47 scenes,
  configurable target, Matchsticks cross-repo import) and
  `tests/test_hook_packaging_v13.py` (strong hook high, weak hook low,
  specific tags/thumbnail). Discover filtering and hook calibration are
  verified on mock/unit data only; no live YouTube call was made for this
  release.

---

## Storytelling Layer (v1.4.0) — Format, Devices, Script Writer, Audit

A script written in two hours on gut feel gets its hook by luck. v1.4.0
adds a storytelling layer (`core/storytelling.py`) so structure is planned
before writing and checked after:

* **Format first.** BORE (Build curiosity, Open loop, Reveal slowly, End
  strong) + 4S first line (Subject clear, Stakes big, Simple, Superclear)
  + Open-Close Loop segments across the scene range, so no stretch runs
  without an open question.
* **Device map before writing.** Every script is checked against a
  19-device catalog (Cold Open, Plant-Payoff, Red Thread, Status Shift,
  Easter Egg, Running Gag, Red Herring, Visual Metaphor, False Lead,
  Fourth Wall, Parallel Storytelling, MacGuffin, Foreshadowing, Callback,
  Dramatic Irony, Ticking Clock, Cliffhanger, Want vs Need, Midpoint
  Reversal) — but none is forced in. The four core devices are expected
  in almost every long script; the rest are planned only where the story
  fits, and anything skipped is reported with a reason (a running gag in
  a revenge story breaks the tone). Plant scenes are paired with their
  payoff scenes, and pack scenes are tagged with the devices landing in
  them. Shorts get a light mode (hook devices only).
* **Script writer.** `a10 story "<topic>" --write --minutes 5` (or
  `a10 pack "<topic>" --write-script`) writes a full narration script on
  the device map — real scene lines, not the topic stuffed into template
  sentences. It is a deterministic offline beat writer: structure is
  guaranteed, voice still benefits from a human/LLM pass, and the beat
  bank currently covers roughly seven minutes before middle beats need
  extending for longer videos.
* **Audit after writing.** `a10 story "<topic>" --script-file script.txt`
  reports which devices are present (with scene evidence), which core
  devices are missing (a defect: fix before production), where a loop
  breaks, and the 4S first-line check. The audit is a labelled heuristic
  over text cues and structure — it detects device-shaped beats, it does
  not judge whether a line carries pain or feeling.
* **Pack integration.** Every production pack now carries a
  `storytelling` section (plan, plus audit when a script exists) and
  per-scene `storytelling_devices` tags. The Matchsticks pack contract is
  unchanged and still imports with no adapter.
* **Tests:** 82 offline tests, including
  `tests/test_storytelling_v14.py` (catalog coverage, plant/payoff
  pairing, skip reasons, Shorts light mode, strong vs flat script audit,
  five-minute writer output, pack integration).

---

## Topic-Driven Writer + Interactive Menu (v1.5.0)

The v1.4.0 writer carried one hardcoded arc (boss / cardboard box) and
poured every topic into it: a 37-second tech Short about DJ came back as
254 words of the boss story, with no DJ and no dialogue. v1.5.0 fixes
that at the root:

* **Interactive menu (`a10 wizard`).** One question at a time, in
  English: write a script for my topic / find a topic (stickman,
  history, finance, tech) / check a title, thumbnail or script; then
  Long or Short; then how many **minutes** (long) or **seconds**
  (Short) the script should be — the user decides, there is no fixed
  length; then characters yes/no and their names; dialogue, narration
  or both; and language (English / Hindi / Hinglish). `a10 menu` now
  lists the wizard and the story writer too. When discover has no gap
  to offer, the wizard says so and uses a labelled seed topic instead
  of pretending it discovered one.
* **The story comes from the topic.** The writer extracts the setup and
  reversal clauses, the topic's own key terms and a concrete detail to
  plant and pay off. A tech topic gets a tech story; the boss arc only
  appears when the topic is about a boss. Named characters are the
  people the script is about, and dialogue mode gives them spoken
  lines (`DJ: "..."`), narration mode none, both mode both.
* **The length is honoured.** Word count lands within ~15% of the asked
  duration at 140 words per minute: a 37-second Short is ~86 words,
  and a 13-minute long script actually reaches ~13 minutes (middle
  beats grow with fresh angles, terms and stage markers; no exact line
  repeats). If a fit ever misses, `writer_note` says so.
* **Flags for direct use.** `a10 story "<topic>" --write` and
  `a10 pack "<topic>" --write-script` accept `--seconds`,
  `--characters "DJ, Aoi"`, `--mode narration|dialogue|both` and
  `--language english|hindi|hinglish`. The Matchsticks pack contract
  is unchanged.
* **Honest limits.** Still a deterministic offline writer, not an LLM:
  structure, topic elements, characters, mode and length are
  guaranteed; voice and pain in a line still benefit from a human/LLM
  pass. Hindi/Hinglish lines use offline templates (Devanagari / Roman
  Hindi) with the topic's own nouns kept as given, labelled in
  `writer_note`.
* **Tests:** 92 offline tests, including
  `tests/test_writer_menu_v15.py` (37-second fit with character and
  dialogue, different topic = different story, 13-minute reach with no
  repeated lines, dialogue/narration modes, Hindi/Hinglish, wizard
  flow, pack contract).
