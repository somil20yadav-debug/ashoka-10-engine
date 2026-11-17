"""
TTS Synthesizer Module for Ashoka-10 Engine (A10)
--------------------------------------------------
Modular, non-spaghetti audio synthesis supporting:
1. Edge-TTS with dynamic SSML emotion & dramatic pause tag parsing (100% Free, Unlimited).
2. Kokoro-82M with automated tag stripping and studio-grade voice delivery (100% Free, Local).
"""

import os
import re
import asyncio
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def clean_script_tags(text: str) -> str:
    """Removes production cues, SFX brackets, and visual tags for clean speech."""
    # Remove bracketed tags like [SFX: ...], [CUE: ...], [VISUAL: ...]
    cleaned = re.sub(r'\[.*?\]', '', text)
    # Remove script headers like VOICE:, TEXT ON SCREEN:
    cleaned = re.sub(r'(?i)\b(voice|narrator|text on screen):\s*', '', cleaned)
    # Collapse multiple whitespaces/newlines
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned

def script_to_ssml(text: str, voice: str = "en-US-GuyNeural") -> str:
    """
    Parses bracketed emotion and pause tags into valid Edge-TTS SSML.
    Supported tags:
    - [whisper] or [whispering]
    - [serious] or [ominous]
    - [pause] or [pause: 1s] or [break: 800ms]
    """
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    ssml_body = []

    for line in lines:
        # Ignore purely visual or SFX cues in speech SSML
        if re.match(r'^\[(SFX|CUE|VISUAL):.*\]$', line, re.IGNORECASE):
            continue

        # Check for break/pause tags
        pause_match = re.search(r'\[(pause|break)(?::\s*([\d\.]+(?:ms|s)?))?\]', line, re.IGNORECASE)
        if pause_match:
            duration = pause_match.group(2) or "750ms"
            if not duration.endswith(('s', 'ms')):
                duration = f"{duration}s"
            ssml_body.append(f'  <break time="{duration}" />')
            line = re.sub(r'\[(pause|break)(?::\s*[\d\.]+(?:ms|s)?)?\]', '', line, flags=re.IGNORECASE).strip()
            if not line:
                continue

        # Check for emotion tags
        if re.search(r'\[(whisper|whispering)\]', line, re.IGNORECASE):
            clean_line = re.sub(r'\[(whisper|whispering)\]', '', line, flags=re.IGNORECASE).strip()
            clean_line = re.sub(r'\[.*?\]', '', clean_line).strip()
            if clean_line:
                ssml_body.append(f'  <mstts:express-as style="whispering">{clean_line}</mstts:express-as>')
        elif re.search(r'\[(serious|ominous|somber)\]', line, re.IGNORECASE):
            clean_line = re.sub(r'\[(serious|ominous|somber)\]', '', line, flags=re.IGNORECASE).strip()
            clean_line = re.sub(r'\[.*?\]', '', clean_line).strip()
            if clean_line:
                ssml_body.append(f'  <mstts:express-as style="serious">{clean_line}</mstts:express-as>')
        else:
            clean_line = re.sub(r'\[.*?\]', '', line).strip()
            if clean_line:
                ssml_body.append(f'  <p>{clean_line}</p>')

    inner_xml = "\n".join(ssml_body)
    ssml = (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="en-US">\n'
        f'  <voice name="{voice}">\n'
        f'{inner_xml}\n'
        '  </voice>\n'
        '</speak>'
    )
    return ssml

async def synthesize_edge(text_or_ssml: str, out_path: str, voice: str = "en-US-GuyNeural", is_ssml: bool = False):
    """Generates audio via Edge-TTS (Free, Unlimited)."""
    import edge_tts
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if is_ssml:
        communicate = edge_tts.Communicate(text_or_ssml, voice)
    else:
        communicate = edge_tts.Communicate(text_or_ssml, voice, rate="-4%", pitch="-2Hz")
    await communicate.save(out_path)
    return out_path

def synthesize_kokoro(text: str, out_path: str, voice: str = "am_adam", speed: float = 1.0):
    """Generates audio via local Kokoro-82M (Free, Local Studio Quality)."""
    import soundfile as sf
    from kokoro import KPipeline

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cleaned = clean_script_tags(text)
    lang_code = 'b' if voice.startswith('b') else 'a'
    pipeline = KPipeline(lang_code=lang_code)

    generator = pipeline(cleaned, voice=voice, speed=speed)
    all_audio = []
    for _, _, audio in generator:
        all_audio.append(audio)

    if all_audio:
        import numpy as np
        combined = np.concatenate(all_audio)
        sf.write(out_path, combined, 24000)
    return out_path

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="A10 Modular TTS Synthesizer")
    parser.add_argument("--engine", choices=["edge", "kokoro"], default="edge", help="TTS Engine to use")
    parser.add_argument("--voice", default="en-US-GuyNeural", help="Voice identifier (e.g., en-US-GuyNeural, am_adam)")
    parser.add_argument("--text", help="Direct text input")
    parser.add_argument("--file", help="Path to text or script file")
    parser.add_argument("--out", default="output.mp3", help="Output file path")
    parser.add_argument("--ssml", action="store_true", help="Parse tags into SSML for Edge-TTS")

    args = parser.parse_args()

    content = args.text
    if args.file and os.path.exists(args.file):
        with open(args.file, "r", encoding="utf-8") as f:
            content = f.read()

    if not content:
        content = "The secret that changed history forever was hidden in plain sight."

    if args.engine == "edge":
        if args.ssml:
            ssml_payload = script_to_ssml(content, voice=args.voice)
            asyncio.run(synthesize_edge(ssml_payload, args.out, voice=args.voice, is_ssml=True))
        else:
            clean_content = clean_script_tags(content)
            asyncio.run(synthesize_edge(clean_content, args.out, voice=args.voice, is_ssml=False))
        print(f"Edge-TTS Audio generated successfully at: {args.out}")
    else:
        out_wav = args.out if args.out.endswith(".wav") else f"{os.path.splitext(args.out)[0]}.wav"
        v = args.voice if args.voice in ["am_adam", "bm_george", "af_bella"] else "am_adam"
        synthesize_kokoro(content, out_wav, voice=v)
        print(f"Kokoro-82M Audio generated successfully at: {out_wav}")
