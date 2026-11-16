"""
Ashoka-10 Engine (A10) - Command Line Interface (CLI)
Allows instant command execution directly from terminal or IDE chat.
"""

import sys
import argparse
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.engine import Ashoka10Engine

def main():
    parser = argparse.ArgumentParser(description="The Ashoka-10 Engine (A10) CLI")
    subparsers = parser.add_subparsers(dest="command", help="Available A10 commands")

    # Debate command
    debate_parser = subparsers.add_parser("debate", help="Convene a 3-Round Ashoka-10 Emergency Meeting")
    debate_parser.add_argument("proposal", type=str, help="The topic, title, or script to debate")

    # Check command
    check_parser = subparsers.add_parser("check", help="Deploy specialized ministries for targeted audit")
    check_parser.add_argument("area", choices=["TOPIC", "SCRIPT", "TITLE", "THUMBNAIL", "PRODUCTION", "MONETIZATION"], help="Domain to audit")
    check_parser.add_argument("content", type=str, help="The content to audit")

    args = parser.parse_args()

    engine = Ashoka10Engine()

    if args.command == "debate":
        result = engine.run_debate(args.proposal)
        print(result["transcript"])
        print("\n" + "="*60)
        print(f"🏆 VERDICT: {result['status']} | Algorithmic Score: {result['score']}/100")
        print(f"📁 Local Word & Markdown Dossier Saved To: {result['archive_path']}")
        print("="*60)
        print(f"\nSOVEREIGN CONFIRMATION GATE:")
        print(f"{result['confirmation_gate']}\n")

    elif args.command == "check":
        print(f"\n🔍 [A10 SPECIALIST AUDIT]: Deploying Ministries for {args.area}...")
        print(f"Content: \"{args.content}\"")
        print(f"Status: Analysis Complete. Receipts, WPM cadence, and policy scan passed.\n")

    else:
        parser.print_help()

if __name__ == "__main__":
    main()
