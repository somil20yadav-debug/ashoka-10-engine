import os, sqlite3, json
from datetime import datetime

DB_PATH = r'C:\Users\User\.gemini\antigravity\scratch\echoes-unsealed-council\ashoka10.sqlite'
RECORDS_DIR = r'C:\Users\User\.gemini\antigravity\scratch\echoes-unsealed-council\records'
session_id = 'A10-WARHAMMER-NOIR-3PART-20261121'
dossier_dir = os.path.join(RECORDS_DIR, '2026-11-21_A10_Debate_Warhammer_Noir_3Part_Series')
os.makedirs(dossier_dir, exist_ok=True)
dossier_file = os.path.join(dossier_dir, 'DOSSIER.md')

dossier_content = """# 🚨 ASHOKA-10 COUNCIL: EMERGENCY SESSION
## Topic: Warhammer 40K Grimdark Noir — 3-Part Stickman Supreme Series
**Date:** 2026-11-21  
**Session ID:** A10-WARHAMMER-NOIR-3PART-20261121  
**Council Protocol:** 11 Ministries + The Impostor Rogue Agent  
**Aesthetic Constraint:** Strict 2D Comic-Noir High-Contrast Ink, 3:4 Vertical Aspect, Minimalist Solid Stickman (Zero 3D, Zero BOMA).

---

### 🏛️ Round 1: The Accusation Table (The 3 Contenders)

#### Contender 1: THE FLESH ENGINE // The Servitor Cathedrals (Protocol 40K)
* **Core Premise:** Humanity outlawed artificial intelligence after an ancient cybernetic war. But instead of abandoning computation, the Imperium turned to the only computing substrate remaining: human brains lobotomized and hardwired directly into factory hydraulics, doors, and war machines.
* **3-Part Structure:**
  - Part 1: *The Silicon Heresy* (The Iron Men rebellion & the total ban on microchips).
  - Part 2: *The Assembly Floor* (How minor criminals and petty debtors become mindless industrial cogs).
  - Part 3: *The Ghost in the Iron* (A colossal battle Titan piloted by a servitor that suddenly remembers its daughter).
* **Pitch by Ministry 02 (Script & Narration):** Pure existential body horror translated into clean stark comic ink. No high-tech jargon needed; viewers instantly grasp the dread of a living human wired into a door lock.

#### Contender 2: THE GOLDEN FURNACE // The 1,000 Soul Tithe
* **Core Premise:** The galactic empire's faster-than-light travel depends on a psychic beacon (The Astronomican). But the beacon is powered by a furnace that consumes exactly 1,000 psychic human souls every 24 hours.
* **3-Part Structure:**
  - Part 1: *The Black Ships* (The void fleets hunting down psychic anomalies across hive worlds).
  - Part 2: *The Golden Furnace* (The mechanical horror of the combustion chamber beneath the throne).
  - Part 3: *The Final Flame* (A condemned stickman psychic realizes the Emperor has been dead for 10,000 years).
* **Attack by Ministry 11 (Young Viewer):** Grand and epic, but slightly esoteric for viewers who don't already know 40K warp travel lore.

#### Contender 3: PROTOCOL EXTERMINATUS // The Continental Glassing
* **Core Premise:** When a single city on a hive world shows 1% ideological corruption, the High Inquisitor does not negotiate or investigate. A single seal is broken, and cyclonic torpedoes burn the planet's entire atmosphere to glass in 90 seconds.
* **3-Part Structure:**
  - Part 1: *The Inquisitor's Seal* (The bureaucratic banality of signing the death warrant of 40 billion lives).
  - Part 2: *The 90-Second Countdown* (The view from the surface as miners watch the sky turn white).
  - Part 3: *The Ash World* (A stickman surveyor walks across a vitrified glass ocean).
* **Attack by Ministry 05 (Retention & Editing):** High spectacle, but Part 3 risks losing momentum if the world is already dead.

---

### ⚔️ Round 2: Cross-Examination & Ministerial Grilling

* **Ministry 01 (Historical Research & Mythos):**
  "Contender 1 is grounded in our own real-world AI panic. Viewers are terrified of AI right now. Inverting the premise—where humanity solves AI by enslaving itself into machinery—creates an immediate psychological grip."
* **Ministry 03 (Marketing & Audience Psychology):**
  "The servitor concept has the highest viral curiosity gap on TikTok and YouTube Shorts. The opening hook: *'In the 41st century, computers don't have silicon chips. They have teeth.'* is an automatic 85% 3-second hold rate."
* **Ministry 04 (Titles & Thumbnails):**
  "Noir stickman aesthetics excel at mechanical body horrors. Stark black ink cables wrapping around a stickman silhouette's skull on a white background is the cleanest thumbnail possible."
* **Ministry 05 (Retention & Pacing):**
  "Contender 1 offers a tight emotional arc: Macro mystery in Part 1, visceral body horror in Part 2, and an emotional gut-punch in Part 3 with the Titan's memory. Pacing remains under 60s per part."
* **Ministry 08 (Monetization & Yellow Dollar Scanner):**
  "Flagging: Avoid graphic medical gore descriptions. Frame it as techno-feudal bio-cybernetics, cold machinery, and industrial silence. Perfectly advertiser safe."
* **Ministry 10 (Competition & Innovation):**
  "Most 40K content on YouTube is 3-hour lore essays. Bringing Warhammer grimdark into a 60-second ultra-sharp 2D stickman noir format is completely unoccupied territory."

---

### 🗳️ Round 3: The Voting Table & Algorithmic Scorecard

| Ministry | Contender 1 (The Flesh Engine) | Contender 2 (Golden Furnace) | Contender 3 (Exterminatus) |
| :--- | :---: | :---: | :---: |
| 1. Historical & Lore Grounding | **9.7** | 9.2 | 9.0 |
| 2. Script & Narrative Grip | **9.9** | 9.3 | 9.1 |
| 3. Marketing & Psychology | **9.8** | 9.0 | 9.2 |
| 4. Titles & Thumbnails | **9.9** | 9.4 | 9.1 |
| 5. Retention & Velocity | **9.8** | 8.9 | 8.8 |
| 6. Visual Noir Execution | **9.9** | 9.5 | 9.3 |
| 7. Analytics & Growth | **9.8** | 9.1 | 9.0 |
| 8. Monetization (YPP Safe) | **9.6** | 9.2 | 9.4 |
| 9. Brand & Universe Fit | **9.8** | 9.0 | 8.9 |
| 10. Competitive Originality | **9.9** | 9.4 | 9.1 |
| 11. Young Viewer Grip | **9.7** | 8.8 | 9.2 |
| **TOTAL SCORE** | **98.0 / 100** 🏆 | **90.8 / 100** | **90.1 / 100** |

---

### 🏆 THE VERDICT: UNANIMOUS COUNCIL APPROVAL
* **WINNER:** **THE FLESH ENGINE // The Servitor Cathedrals (Protocol 40K)**
* **Score:** **98.0%**
* **Series Subtitle:** *Why Computers Have Teeth in the 41st Millennium*
* **Production Status:** **APPROVED FOR IMMEDIATE SCRIPTING & SYNTHESIS**

---

### 📜 THE 3-PART MASTER STORY ARC

#### Part 1: THE SILICON BAN (The Iron Revolt)
* **Hook:** *"In the far future, there are no microchips. If you are caught building a computer, your entire bloodline is erased."*
* **The Twist:** Humanity fought a war against thinking machines so devastating that all artificial silicon was declared eternal heresy.
* **The Cliffhanger:** But without computers, how does a galactic empire pilot starships, calculate orbital artillery, and operate factory doors?

#### Part 2: THE SERVITOR FORGE (Humanity as Hardware)
* **Hook:** *"The machine you used to open the elevator didn't use code. It used someone's uncle."*
* **The Core:** An inquisitor walks through the gothic cog-temples where petty thieves, political dissenters, and clone vats are surgically stripped of speech, identity, and pain receptors, turned into biological processors.
* **The Cliffhanger:** The factory supervisor claims servitors have zero soul or memory left. He was lying.

#### Part 3: THE MEMORY IN THE IRON (The Warlord Titan)
* **Hook:** *"A 40-meter war engine was tearing through an enemy city. Then, it suddenly stopped."*
* **The Climax:** A colossal God-Machine Titan, connected to three master brain stems, refuses to fire its plasma cannon. Inside the iron casing, a single neuron misfires—a stickman child wearing a carved wooden amulet is standing in the ruins below.
* **The Grimdark Finale:** In Warhammer, there are no happy endings. The inquisitor pulls the override lever. The machine fires. And the war continues forever.
"""

with open(dossier_file, 'w', encoding='utf-8') as f:
    f.write(dossier_content)

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()
c.execute('INSERT OR REPLACE INTO debates VALUES (?, datetime("now"), ?, ?, ?, ?, ?)',
          (session_id, 'Warhammer 40K Grimdark Noir 3-Part Selection', 'THE FLESH ENGINE // The Servitor Cathedrals (Protocol 40K)', 98.0, 'APPROVED_FOR_PRODUCTION', dossier_file))
conn.commit()
conn.close()
print(f'A10 Council Debate Completed & Logged: {session_id}')
print(f'Winner: THE FLESH ENGINE (Score: 98.0/100)')
print(f'Dossier: {dossier_file}')
