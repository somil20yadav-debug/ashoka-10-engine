import sys, os, json
sys.path.append(r'C:\Users\User\.gemini\antigravity\scratch\echoes-unsealed-council\core')
sys.path.append(r'C:\Users\User\.gemini\antigravity\scratch\echoes-unsealed-council\core\linters')

from yellow_dollar import YellowDollarScanner
from cadence import RetentionCadenceAnalyzer

script_path = r'C:\Users\User\StickmanHybrid\nalanda\VO_FOR_ELEVENLABS.txt'

with open(script_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Yellow Dollar Scanner
scanner = YellowDollarScanner()
yd_res = scanner.scan_text(text)

# 2. Cadence Analyzer
cadence = RetentionCadenceAnalyzer(avg_wpm=145.0)
cad_res = cadence.analyze_script(text)

print("=== YELLOW DOLLAR SCAN RESULT ===")
print(f"Status: {yd_res['status']}")
print(f"Risk Score: {yd_res['risk_score']}")
print(f"Violations Found: {yd_res['violations_found']}")
for v in yd_res['flagged_items']:
    print(f" - [{v['severity']}] '{v['flagged_phrase']}' ({v['category']}) -> Swap: '{v['safe_alternative']}'")

print("\n=== CADENCE & PACING RESULT ===")
print(f"Total Words: {cad_res.get('total_word_count', len(text.split()))}")
print(f"Est. Duration: {cad_res.get('estimated_duration_sec', 0):.2f}s ({cad_res.get('estimated_duration_formatted', '')})")
print(f"Pacing Alert / Danger Zones: {cad_res.get('danger_zone_count', 0)}")

video_path = r'C:\Users\User\StickmanHybrid\nalanda\exports\nalanda_master_1440p.mp4'
if os.path.exists(video_path):
    print(f"\nVideo Master Exists: {os.path.basename(video_path)} ({os.path.getsize(video_path)/(1024*1024):.1f} MB)")
