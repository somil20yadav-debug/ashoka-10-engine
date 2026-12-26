# A10 Architecture

One file, one job. If you are new here, this page is the map: where things
live, where a new thing goes, and which file to open when something breaks.

## The flow

```
topic ──► discover / debate (council) ──► storytelling plan ──► writer
              │                              │                     │
              ▼                              ▼                     ▼
        competitor data                 device map            script + audit
              │                                                    │
              ▼                                                    ▼
        outcomes (real views) ──► lessons ──► next script opens better
```

A10 decides and writes. Rendering is [Matchsticks](https://github.com/somil20yadav-debug/matchsticks)' job;
the production pack (`core/production.py`) is the hand-off contract.

## Files

| File | One job |
|---|---|
| `core/cli.py` | Commands and the menu. Thin: parse, call, print JSON. |
| `core/wizard.py` | Menu questions, one at a time (no commands to write). |
| `core/engine.py` | The 11-ministry council debate and scoring. |
| `core/gateway.py` | LLM calls. Keys come from `.env`, never from code. |
| `core/discover.py` | Topic gaps: high outlier, low saturation. |
| `core/youtube_recon.py` | Competitor data via YouTube API or the secure helper bridge (key never enters A10). |
| `core/storytelling.py` | Public door only. Re-exports the three files below. |
| `core/storytelling_devices.py` | Device catalog + format skeleton (BORE, 4S, Open-Close Loop) + plan. |
| `core/storytelling_audit.py` | Audit a written script against the catalog. |
| `core/storytelling_writer.py` | Topic-driven offline script writer; applies outcome lessons. |
| `core/production.py` | Production pack for Matchsticks (scenes, titles, tags). |
| `core/outcomes.py` | Learning from real results: Long/Shorts apart, winner-vs-loser lessons, competitor lessons. |
| `core/learning.py` | Studio CSV import, post-mortems, rubric recalibration (YES-gated). |
| `core/queue.py` | Weekly topic queue, duplicate guard, `record-result`. |
| `core/db.py` | SQLite schema and migrations. New column = add here, old DBs migrate themselves. |
| `core/config.py` | Paths and settings loading (`config/*.yaml`). |
| `core/backup.py` | `a10 backup`: database + config copy, never keys. |
| `core/doctor.py` | Health check: config, keys set/not-set, offline state. |
| `core/archiver.py` | Debate dossier export (md/docx/json). |
| `core/evidence.py`, `core/eval.py` | Evidence checks; predicted-vs-real evaluation. |
| `core/linters/` | Title/script lint rules (cadence, yellow-dollar). |
| `core/niches.py` + `config/niches.yaml` | Niche profiles: history, stickman, finance, tech, lifestyle, charisma, story, general. |
| `core/handoff.py`, `core/mcp_bridge.py`, `core/auth.py`, `core/cache.py` | YES-gate hand-off, MCP bridge, auth, response cache. |

## Adding something new

- **New niche** → one profile in `config/niches.yaml`. No code.
- **New storytelling device** → one entry in `DEVICES` in
  `core/storytelling_devices.py` (tier, placement, cues). Plan and audit
  pick it up automatically.
- **New command** → parser + one `if` in `core/cli.py`, logic in its own
  `core/<name>.py`, one line in the menu, one test.
- **New data column** → `core/db.py` CREATE TABLE **and** the
  `_ensure_table_columns` migration list, so existing databases upgrade.
- **New lesson signal** → `core/outcomes.py` `SHAPES` or `lessons()`;
  the writer only reads the lessons dict, so it needs no change.

## When something breaks, open this first

| Symptom | File |
|---|---|
| Script ignores topic / wrong length / no dialogue | `core/storytelling_writer.py` |
| Audit says a device is missing | `core/storytelling_audit.py` (cues in `storytelling_devices.py`) |
| Lessons empty or wrong | `core/outcomes.py`, then check `my_videos.video_format` is set |
| Competitor data empty | `core/youtube_recon.py`, then `a10 doctor` (key/helper) |
| Debate/score looks wrong | `core/engine.py`, rubric in `config/rubric.yaml` |
| Database error after update | `core/db.py` migrations |
| Menu question flow | `core/wizard.py` |
| Pack rejected by Matchsticks | `core/production.py` (the contract) |

## Rules that keep it future-proof

1. One file, one job; a file past ~600 lines is a smell — split by job,
   keep the old import path as a re-export door.
2. No key in code, config, logs, or commits. `.env` or the secure helper
   bridge only; `a10 doctor` reports set/not-set, never values.
3. Never fabricate a metric. Public API gives views; retention/CTR are
   Studio-only and are labelled as such wherever lessons are shown.
4. Long and Shorts outcomes never mix — separate rows, separate lessons.
5. Every behaviour change leaves a test; `pytest` must stay green.
6. Errors say what failed and what to do next, in plain English.
