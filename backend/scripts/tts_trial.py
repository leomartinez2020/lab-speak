"""Step 5 (spec 7.1): trial Gemini TTS on 10 hard words, normal and slow.

Standalone: no Django, database or S3. Reads GEMINI_API_KEY from the repository's
.env (never printed). Writes WAV files to tts_trial_output/{model}_{voice}/.

Usage (from backend/):
    uv run python scripts/tts_trial.py --dry-run       # list files, call nothing
    uv run python scripts/tts_trial.py                 # 20 files
    uv run python scripts/tts_trial.py --model gemini-3.8-flash-lite-tts --voice Kore
    uv run python scripts/tts_trial.py --word stoichiometry --text "stoy-kee-AH-muh-tree"

API shape checked against the Gemini speech-generation docs (Interactions API):
the text is a verbatim transcript; tone and pace go in the speech_metadata style;
unary output is a ready WAV file (24 kHz, mono, 16-bit).
"""

from __future__ import annotations

import argparse
import base64
import io
import os
import re
import sys
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

WORDS = [
    "stoichiometry",
    "cache",
    "enzyme",
    "mitochondria",
    "schema",
    "chromatography",
    "isomer",
    "algorithm",
    "phenolphthalein",
    "hypothesis",
]

STYLES = {
    "normal": "clear and neutral, like a dictionary pronunciation",
    "slow": "clear and neutral, speaking slowly",
}

EXPECTED_FORMAT = (24_000, 1, 2)  # rate, channels, sample width in bytes
RETRY_DELAYS = (1, 2, 4)  # seconds; exponential backoff on 429 and 5xx


@dataclass(frozen=True)
class WavInfo:
    frames: int
    rate: int
    channels: int
    sample_width: int

    @property
    def seconds(self) -> float:
        return self.frames / self.rate

    def describe(self) -> str:
        return (
            f"{self.seconds:.1f}s, {self.rate} Hz, {self.channels} ch, {8 * self.sample_width}-bit"
        )


def inspect_wav(audio: bytes) -> WavInfo:
    """Raise ValueError unless the bytes are a readable WAV with at least one frame."""
    if not audio:
        raise ValueError("empty audio")
    try:
        with wave.open(io.BytesIO(audio)) as wav:
            info = WavInfo(
                wav.getnframes(), wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
            )
    except (wave.Error, EOFError) as error:
        raise ValueError(f"not a readable WAV: {error}") from error
    if info.frames == 0:
        raise ValueError("WAV has no audio frames")
    return info


def format_warning(info: WavInfo) -> str | None:
    if (info.rate, info.channels, info.sample_width) != EXPECTED_FORMAT:
        return "expected 24000 Hz, mono, 16-bit"
    return None


def status_of(error: Exception) -> int | None:
    """HTTP status from either SDK error family (interactions: status_code; legacy: code)."""
    for attr in ("status_code", "code"):
        value = getattr(error, attr, None)
        if isinstance(value, int):
            return value
    return None


def is_retryable(error: Exception) -> bool:
    status = status_of(error)
    if status is not None:
        return status == 429 or status >= 500
    try:
        import httpx
    except ImportError:  # pragma: no cover
        return False
    return isinstance(error, httpx.TransportError)


def synthesize(client, text: str, style: str, model: str, voice: str) -> bytes:
    interaction = client.interactions.create(
        model=model,
        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                        "annotations": [{"type": "speech_metadata", "style": style}],
                    }
                ],
            }
        ],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]},
    )
    return base64.b64decode(interaction.output_audio.data)


def synthesize_with_retry(
    client, text, style, model, voice, sleep: Callable[[float], None] = time.sleep
) -> bytes:
    for attempt, delay in enumerate((*RETRY_DELAYS, None)):
        try:
            return synthesize(client, text, style, model, voice)
        except Exception as error:
            if delay is None or not is_retryable(error):
                raise
            print(f"      retry {attempt + 1} in {delay}s ({status_of(error) or 'network'})")
            sleep(delay)
    raise AssertionError("unreachable")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "text"


def existing_is_valid(path: Path) -> bool:
    try:
        inspect_wav(path.read_bytes())
        return True
    except (OSError, ValueError):
        return False


def write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".wav.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def make_client():
    from google import genai

    if not os.getenv("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is not set (add it to the .env at the repository root)")
    # The TTS docs pin v1beta; google-genai 3.x would otherwise default to v1.
    return genai.Client(http_options={"api_version": "v1beta"})


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=os.getenv("GEMINI_TTS_MODEL") or "gemini-3.8-flash-tts")
    parser.add_argument("--voice", default=os.getenv("GEMINI_TTS_VOICE") or "Iapetus")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "tts_trial_output")
    parser.add_argument("--force", action="store_true", help="regenerate existing files")
    parser.add_argument("--dry-run", action="store_true", help="list files, call nothing")
    parser.add_argument("--word", help="only this word")
    parser.add_argument("--text", help="transcript override, e.g. a respelling (needs --word)")
    args = parser.parse_args(argv)
    if args.text and not args.word:
        parser.error("--text needs --word")
    return args


def main(argv: list[str] | None = None, client=None, sleep=time.sleep) -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env", override=False)
    except ImportError:  # pragma: no cover
        pass
    args = parse_args(argv)

    words = [args.word] if args.word else WORDS
    folder = args.out / f"{args.model}_{args.voice}"
    suffix = f"_text-{slugify(args.text)}" if args.text else ""
    generated = skipped = failures = 0

    if not args.dry_run and client is None:
        client = make_client()

    for word in words:
        transcript = args.text or word
        for variant, style in STYLES.items():
            path = folder / f"{word}_{variant}{suffix}.wav"
            if args.dry_run:
                print(f"would generate {path}  text={transcript!r} style={style!r}")
                continue
            if path.exists() and not args.force and existing_is_valid(path):
                print(f"skip  {path}")
                skipped += 1
                continue
            try:
                audio = synthesize_with_retry(
                    client, transcript, style, args.model, args.voice, sleep=sleep
                )
                info = inspect_wav(audio)
                write_atomically(path, audio)
                warning = format_warning(info)
                print(
                    f"ok    {path} ({info.describe()})"
                    + (f"  WARNING: {warning}" if warning else "")
                )
                generated += 1
            except Exception as error:  # one bad word must not stop the batch
                failures += 1
                print(f"FAIL  {path}: {type(error).__name__}: {error}", file=sys.stderr)

    if not args.dry_run:
        print(f"done: {generated} generated, {skipped} skipped, {failures} failed -> {folder}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
