# The Ashoka-10 Engine (A10)

### *Adversarial Multi-Agent Governance Protocol for Algorithmic YouTube Growth*

---

## 1. Project Overview & Origin

Inspired by Emperor Ashoka’s legendary council of the **Nine Unknown Men**—where each master guarded one dangerous, specialized domain of human knowledge—and fused with the intelligence community's **"Tenth Man Doctrine"** (mandated opposition against consensus), the **Ashoka-10 Engine (A10)** is an institutional decision-making system designed to scale and monetize *Echoes Unsealed*.

Rather than relying on creator guesswork, every documentary topic, script hook, and packaging asset must survive an intense, 3-round **"Among Us" style Emergency Meeting** adjudicated by 10 specialized ministries and 1 rogue "Bored Viewer" agent.

```text
               ┌────────────────────────────────────────────────────────┐
               │                THE ASHOKA-10 ENGINE (A10)              │
               │         10 Specialized Ministries + 1 Impostor         │
               └───────────────────────────┬────────────────────────────┘
                                           │
         ┌─────────────────────────────────┼────────────────────────────────┐
         ▼                                 ▼                                ▼
[Historical & Script]            [Audience & Algorithm]           [Finance & Governance]
• 1. Historical Research         • 3. Marketing & Psychology      • 8. Monetization & Finance
• 2. Script & Narration          • 4. Titles & Thumbnails         • 9. Brand & Community
• 5. Retention & Editing         • 7. Analytics & Growth          • 10. Competition & Innovation
• 6. Production & Technology                                      • 11. Young Viewer (Red Team)
```

---

## 2. The Full Government (11 Ministries)

| Ministry | What It Must Judge |
|---|---|
| **1. Historical Research** | Accuracy, sources, historical credibility |
| **2. Script & Narration** | Storytelling, voice tags, emotional delivery |
| **3. Marketing & Audience Psychology** | Audience demand, curiosity, emotional connection |
| **4. Titles & Thumbnails** | Packaging, click appeal, visual promise |
| **5. Retention & Editing** | Scene duration, pacing, hooks, watch time |
| **6. Production & Technology** | Antigravity workflow, image generation, movement |
| **7. Analytics & Growth** | CTR, retention, subscribers, channel growth |
| **8. Monetization & Finance** | Production cost, efficiency, YPP sustainability |
| **9. Brand & Community** | Echoes Unsealed identity, BOMA, returning viewers |
| **10. Competition & Innovation** | Competitor standards, originality, stronger alternatives |
| **11. Young Viewer** | Understandability, excitement, boredom, recommendation potential |

---

## 2. Core Operational Pillars

1. **The 3-Round Emergency Meeting:** Timed 2-minute adversarial debates (Accusation Table $\rightarrow$ Cross-Exam & Receipts $\rightarrow$ Voting Table & Ejection).
2. **The "Angle Inverter":** Flips saturated historical topics into fresh, high-CTR underdog perspectives.
3. **The "Yellow Dollar" Scanner:** Scans narration for advertiser-unfriendly keywords and replaces them with monetization-safe phrasing.
4. **Retention Cadence Mapping:** Calculates word-per-minute (WPM) narration rhythm with visual cut cues every 7 seconds.
5. **Algorithmic Priming:** Generates 3 YouTube Community Tab polls 48 hours prior to launch.
6. **Post-Mortem Feedback Loop (`POST-MORTEM`):** Ingests live YouTube Studio CTR and retention data to dynamically calibrate ministry voting weights.
7. **The Human Authorization Gate (Sovereign Rule):** The engine organizes all shot breakdowns and packaging specs, but **never** initiates asset generation without explicit creator confirmation:  
   > *"I am ready with all shot breakdowns, scene cues, and asset specifications. If you say YES, I will proceed."*

---

## 3. Command Suite

| Command | Action |
|---|---|
| `DEBATE ON [Proposal]` | Calls the full 3-round Ashoka-10 Emergency Meeting. |
| `CHECK TOPIC` | Deploys Ministries 1, 3, 7, 10 for rapid demand & competition audit. |
| `CHECK SCRIPT` | Deploys Ministries 1, 2, 5 for accuracy, emotional hooks & retention drops. |
| `CHECK TITLE` | Deploys Ministries 3, 4, 10 for curiosity gap, CTR, and rival contrast. |
| `CHECK THUMBNAIL` | Deploys Ministries 3, 4, 9, 10 for visual hierarchy & brand edge. |
| `CHECK PRODUCTION` | Deploys Ministries 2, 5, 6 for scene tempo & asset feasibility. |
| `CHECK MONETIZATION` | Deploys Ministries 7, 8, 9 for CPM safety, YPP eligibility & community trust. |
| `FULL MINISTRY CHECK` | Deploys all 10 Ministries for a complete channel or video dossier audit. |
| `POST-MORTEM [Video]` | Ingests studio analytics to update internal agent memory. |

---

## 4. Tech Stack & Codebase Composition (100% Ratio)

| Technology | Percentage | Implementation in Project |
|---|---|---|
| **Python** | **55%** | Core multi-agent engine, parallel thread execution (`ThreadPoolExecutor`), linters (Yellow Dollar & Retention Cadence), YouTube recon, and Word `.docx` generator. |
| **TypeScript / Node** | **20%** | Universal Model Context Protocol (MCP) server (`src/index.ts`) connecting the engine directly into AI IDEs (Antigravity, Cursor, Claude Code). |
| **SQL / SQLite** | **10%** | Relational database (`core/db.py`), tables for votes/debates/post-mortems, and WAL-mode performance. |
| **JSON & Markdown** | **10%** | Dynamic policy engine (`config/youtube_policy.json`), parliamentary protocols, and scorecards. |
| **Docker & Git** | **5%** | Containerized deployment (`Dockerfile`, `docker-compose.yml`), security auth guard, and version control. |
| **TOTAL** | **100%** | **Complete Full-Stack Adversarial AI System** |

---

## 5. Free Voice Synthesis & Script Tag Pipeline (Zero Credit Exhaustion)

To eliminate dependency on expensive third-party credit-limited APIs (e.g. ElevenLabs free tier burnout), A10 includes a modular, dual-engine voice pipeline in `core/tts_synthesizer.py`:

| Engine | Mechanism | Handling of Script Tags | Best For |
|---|---|---|---|
| **Edge-TTS (SSML)** | Microsoft Neural Speech (Cloud, Unlimited) | **Converts tags into SSML:** parses `[whisper]`, `[serious]`, and `[pause: Xs]` into dynamic voice delivery styles and silence breaks. | Dynamic narration with emotional shifts and suspense pauses. |
| **Kokoro-82M** | Local 82M Neural Model (`am_adam`, `bm_george`) | **Automated Tag Stripper:** regex strips `[SFX: ...]` and bracket cues, generating clean, human studio-grade voiceover. | Deep documentary tone with warm vocal textures. |

### CLI Usage:

```bash
# Edge-TTS with full SSML tag emotion & dramatic pauses:
python -m core.tts_synthesizer --engine edge --ssml --voice en-US-GuyNeural --text "[serious] History was sealed. [pause: 800ms] [whisper] But the truth escaped." --out narration.mp3

# Kokoro-82M studio voice with automated tag cleaning:
python -m core.tts_synthesizer --engine kokoro --voice am_adam --text "[SFX: Gavel] History tells a lie." --out narration.wav
```

---

## 6. Repository Structure

```text
echoes-unsealed-council/
├── README.md              # The Ashoka-10 Engine (A10) architecture & thesis
├── COUNCIL_PROTOCOL.md    # 11 personas, 3-round emergency meeting, and confirmation gate
├── SCORECARD.md           # 100-point weighted algorithmic evaluation rubric
├── PROMPT_TEMPLATE.md     # Universal, model-agnostic A10 prompt for any LLM
├── core/
│   ├── engine.py          # Parallel A10 multi-agent orchestrator
│   ├── tts_synthesizer.py # Matchstick-straight Edge-TTS & Kokoro dual synthesizer
│   ├── full_check.py      # Full 11-ministry verification test suite
│   ├── archiver.py        # Automated dossier & Word (.docx) generator
│   └── youtube_recon.py   # Live YouTube metadata grounding
└── records/               # Production dossiers & debate transcripts
```
