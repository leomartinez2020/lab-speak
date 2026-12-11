"""Step 5: generate trial audio for 10 hard words with Gemini TTS.

Usage:
    pip install "google-genai>=2.25.0" python-dotenv
    # put GEMINI_API_KEY in .env
    python tts_trial.py             # normal and slow, 20 files
    python tts_trial.py --dry-run   # list the files, call nothing
"""

import argparse
import base64
import io
import os
import sys
import wave
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

WORDS = [
    "stoichiometry", "cache", "enzyme", "mitochondria", "schema",
    "chromatography", "isomer", "algorithm", "phenolphthalein", "hypothesis",
]

STYLES = {
    "normal": "clear and neutral, like a dictionary pronunciation",
    "slow": "clear and neutral, speaking slowly",
}


def synthesize(client, text: str, style: str, model: str, voice: str) -> bytes:
    interaction = client.interactions.create(
        model=model,
        input=[{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{"type": "speech_metadata", "style": style}],
            }],
        }],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]},
    )
    return base64.b64decode(interaction.output_audio.data)


def duration_seconds(audio: bytes) -> float:
    """Raise if the bytes are not a readable, non-empty WAV."""
    with wave.open(io.BytesIO(audio)) as wav:
        if wav.getnframes() == 0:
            raise ValueError("empty audio")
        return wav.getnframes() / wav.getframerate()


def main() -> int:
    load_dotenv(find_dotenv(usecwd=True))
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"))
    parser.add_argument("--voice", default=os.getenv("GEMINI_TTS_VOICE", "Iapetus"))
    parser.add_argument("--out", type=Path, default=Path("tts_trial_output"))
    parser.add_argument("--force", action="store_true", help="regenerate existing files")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    client = None
    if not args.dry_run:
        from google import genai

        client = genai.Client()  # reads GEMINI_API_KEY

    folder = args.out / f"{args.model}_{args.voice}"
    failures = 0

    for word in WORDS:
        for variant, style in STYLES.items():
            path = folder / f"{word}_{variant}.wav"
            if args.dry_run:
                print(f"would generate {path}")
                continue
            if path.exists() and not args.force:
                print(f"skip  {path}")
                continue
            try:
                audio = synthesize(client, word, style, args.model, args.voice)
                seconds = duration_seconds(audio)
                folder.mkdir(parents=True, exist_ok=True)
                path.write_bytes(audio)
                print(f"ok    {path} ({seconds:.1f}s)")
            except Exception as error:  # one bad word must not stop the batch
                failures += 1
                print(f"FAIL  {path}: {error}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
