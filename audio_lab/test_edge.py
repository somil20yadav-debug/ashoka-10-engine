import os
import asyncio
import re

async def test_edge_tts():
    import edge_tts
    
    output_dir = "C:/Users/User/.gemini/antigravity/scratch/echoes-unsealed-council/audio_lab"
    os.makedirs(output_dir, exist_ok=True)
    
    # 1. Plain text with GuyNeural (Investigative / Deep)
    plain_text = "History tells us Bread and Circuses was doomed by fate. What they never taught you... is that the betrayal began from inside the inner circle."
    
    communicate = edge_tts.Communicate(plain_text, "en-US-GuyNeural", rate="-5%", pitch="-2Hz")
    out_file1 = os.path.join(output_dir, "edge_plain_guy.mp3")
    await communicate.save(out_file1)
    print(f"[Edge-TTS] Generated: {out_file1} (Size: {os.path.getsize(out_file1)} bytes)")
    
    # 2. SSML with expressive whispering and dramatic pause
    ssml_text = """
    <speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="en-US">
      <voice name="en-US-GuyNeural">
        <mstts:express-as style="serious">
          History tells us Bread and Circuses was doomed by fate.
        </mstts:express-as>
        <break time="800ms" />
        <mstts:express-as style="whispering">
          What they never taught you... is that the betrayal began from inside the inner circle.
        </mstts:express-as>
      </voice>
    </speak>
    """.strip()
    
    communicate_ssml = edge_tts.Communicate(ssml_text, "en-US-GuyNeural")
    out_file2 = os.path.join(output_dir, "edge_ssml_tags.mp3")
    await communicate_ssml.save(out_file2)
    print(f"[Edge-TTS SSML] Generated: {out_file2} (Size: {os.path.getsize(out_file2)} bytes)")

    # 3. British documentary narrator (ChristopherNeural or RyanNeural)
    communicate_ryan = edge_tts.Communicate(plain_text, "en-GB-RyanNeural", rate="-4%")
    out_file3 = os.path.join(output_dir, "edge_british_ryan.mp3")
    await communicate_ryan.save(out_file3)
    print(f"[Edge-TTS Ryan] Generated: {out_file3} (Size: {os.path.getsize(out_file3)} bytes)")

if __name__ == "__main__":
    asyncio.run(test_edge_tts())
