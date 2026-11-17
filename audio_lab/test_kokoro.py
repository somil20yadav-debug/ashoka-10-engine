import os
import re
import soundfile as sf
from kokoro import KPipeline

output_dir = "C:/Users/User/.gemini/antigravity/scratch/echoes-unsealed-council/audio_lab"
os.makedirs(output_dir, exist_ok=True)

raw_script = """
[SFX: Heavy Gavel Hit @ 0:00]
History tells us Bread and Circuses was doomed by fate.
[CUE: Quick Zoom to Burning Archive @ 0:06]
What they never taught you is that the betrayal began from inside the inner circle.
"""

# Strip out bracket tags
cleaned = re.sub(r'\[.*?\]', '', raw_script).strip()
cleaned = " ".join(cleaned.split())

print("Cleaned text for Kokoro:", cleaned)

pipeline = KPipeline(lang_code='a')
generator = pipeline(cleaned, voice='am_adam', speed=1.0)

for i, (gs, ps, audio) in enumerate(generator):
    out_path = os.path.join(output_dir, f"kokoro_am_adam_{i}.wav")
    sf.write(out_path, audio, 24000)
    print(f"[Kokoro] Generated: {out_path} (Size: {os.path.getsize(out_path)} bytes)")
