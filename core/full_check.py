import sys
import os
from pathlib import Path

council_path = Path(__file__).resolve().parent.parent
if str(council_path) not in sys.path:
    sys.path.insert(0, str(council_path))

from core.engine import Ashoka10Engine

engine = Ashoka10Engine()
proposal = "The Yakuza — Japan's Criminal Underworld (Corporate Saboteur & BOMA Stickman Hybrid)"

context = (
    f"Proposal: {proposal}\n"
    "Target Channel: Echoes Unsealed\n"
    "Production Format: BOMA Stickman Hybrid Animation\n"
    "Winning Angle: Corporate Extortion (Sōkaiya) & Sudden Downfall from Anti-Gang Laws\n"
    "Retention Target: 145 WPM narration rhythm, 6.5s audio/visual reset cues\n"
    "Packaging: Option A (The Secret Corporate Syndicate Japan Tried to Erase) / Option B (How the World's Wealthiest Mafia Destroyed Itself)\n"
    "Thumbnail: BOMA in red scarf/straw hat holding declassified dossier against corporate skyscraper\n"
    "Distribution Funnel: 1 Master Long-form (10-12m) + 2 Shorts (<45s) + T-48h Community Tab Poll\n"
)

print("🚨 FULL 11-MINISTRY AUDIT CONVENED 🚨\n")
results = []
for m_id, name, mandate in engine.roster_meta:
    agent = engine.agents[m_id]
    vote = agent.cast_vote(proposal, context)
    results.append(vote)
    print(f"• Ministry {m_id} ({name}): [{vote['verdict']}] Score: {vote['score']}/100")
    print(f"  - Evidence: {vote['evidence']}")
    print(f"  - Risk: {vote['risk']}")

avg_score = sum(r["score"] for r in results) / len(results)
approvals = sum(1 for r in results if r["verdict"] == "APPROVE")
print("\n" + "="*60)
print(f"🏆 FULL COUNCIL VERDICT: {'GREENLIT' if avg_score >= 80 and approvals >= 8 else 'REVISE'}")
print(f"📊 11-Ministry Average Score: {avg_score:.1f}/100")
print(f"🗳️ Vote Tally: {approvals} APPROVE / {len(results)-approvals} REVISE/REJECT")
print("="*60)
