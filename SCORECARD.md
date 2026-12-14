# The 100-Point Algorithmic Scorecard

> Single source of truth: [`config/rubric.yaml`](config/rubric.yaml) (currently `v1.0.0`). Every contested decision is evaluated against this weighted rubric, and the rubric version is stored on every run.

---

## Evaluation Grid

| Evaluation Dimension | Weight | Primary Evaluating Ministries | High-Score Indicator | Low-Score Indicator |
|---|---:|---|---|---|
| **Audience Demand & Curiosity** | **20 pts** | `03` Marketing, `07` Analytics | Strong search/browse demand and clear emotional intrigue. | Niche topic with weak organic discovery. |
| **Opening Hook & Story Arc** | **15 pts** | `02` Script, `09` Brand | First 30s establishes immediate tension and mystery. | Slow expository preamble; confusing start. |
| **Historical Credibility** | **15 pts** | `01` Historical Research | Primary sources verified; clean historical narrative. | Dubious facts, disproven myths, or loose speculation. |
| **Title & Thumbnail Potential** | **15 pts** | `04` Titles & Thumbnails | Readable visual focal point and high-contrast curiosity gap. | Text-heavy, cluttered, or misleading clickbait. |
| **Viewer Retention Potential** | **15 pts** | `05` Retention, `11` Young Viewer | Steady pacing with recurring curiosity payoffs. | Predictable mid-video slump; repetitive pacing. |
| **Production Feasibility** | **10 pts** | `06` Production & Tech | Assets cleanly generable; realistic editing turnaround. | Excessive complex assets that bottleneck production. |
| **Monetization & Advertiser Safety** | **10 pts** | `08` Monetization, `10` Competition | Advertiser-safe framing with low demonetization risk. | Graphic violence/tragedy triggers inviting yellow-dollar limits. |
| **TOTAL SCORE** | **100 pts** | **Council** | | |

---

## Verdict Thresholds (`config/rubric.yaml`)

* **85–100 Points AND >= 5 Ministry Approvals (`GREENLIT`):** Direct Greenlight. Proceed to the creator confirmation gate and production dossier.
* **70–84 Points, OR >= 85 with < 5 Approvals (`REVISE`):** Conditional Revise. Address flagged ministry risks before production.
* **< 70 Points (`REJECTED`):** Rejected. Shelve or invert the angle before re-submitting.
