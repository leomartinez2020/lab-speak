"""Text-to-speech behind an interface (spec sections 4 and 7).

GeminiTTS uses the Interactions API as documented in the Gemini speech-generation
guide (checked in step 5): the text is a verbatim transcript, tone and pace go in
the speech_metadata style, and unary output is a WAV file (24 kHz, mono, 16-bit).
Public requests never call this; only generate_audio does (spec section 3).
"""

from __future__ import annotations

import base64
import io
import math
import struct
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings

RETRY_DELAYS = (1, 2, 4)  # seconds; exponential backoff on 429, 5xx and network errors
# Without a timeout a Gemini call that never answers hangs generate_audio forever.
# A normal call takes about 20 s. The SDK option is in milliseconds.
REQUEST_TIMEOUT_MS = 90_000


class TTSClient(Protocol):
    def synthesize(self, transcript: str, style: str, model: str, voice: str) -> bytes: ...


@dataclass(frozen=True)
class WavInfo:
    frames: int
    rate: int
    channels: int
    sample_width: int

    @property
    def seconds(self) -> float:
        return self.frames / self.rate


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
    import httpx

    # The Interactions client wraps timeouts and connection failures in its own
    # APITimeoutError / APIConnectionError, with the httpx error as the cause.
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, httpx.TransportError):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


def with_retries(call: Callable[[], bytes], sleep: Callable[[float], None] = time.sleep) -> bytes:
    for delay in (*RETRY_DELAYS, None):
        try:
            return call()
        except Exception as error:
            if delay is None or not is_retryable(error):
                raise
            sleep(delay)
    raise AssertionError("unreachable")


class GeminiTTS:
    def __init__(self, client=None, sleep: Callable[[float], None] = time.sleep):
        if client is None:
            from google import genai

            # The TTS docs pin v1beta; google-genai 3.x would otherwise default to v1.
            client = genai.Client(
                http_options={"api_version": "v1beta", "timeout": REQUEST_TIMEOUT_MS}
            )
        self.client = client
        self.sleep = sleep

    def _call(self, transcript: str, style: str, model: str, voice: str) -> bytes:
        interaction = self.client.interactions.create(
            model=model,
            input=[
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": transcript,
                            "annotations": [{"type": "speech_metadata", "style": style}],
                        }
                    ],
                }
            ],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice}]},
        )
        return base64.b64decode(interaction.output_audio.data)

    def synthesize(self, transcript: str, style: str, model: str, voice: str) -> bytes:
        return with_retries(lambda: self._call(transcript, style, model, voice), self.sleep)


def tone_wav(seconds: float = 0.5, hz: float = 440.0, rate: int = 24_000) -> bytes:
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * hz * i / rate)))
        for i in range(int(seconds * rate))
    )
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(frames)
    return buffer.getvalue()


class FakeTTS:
    """A short tone per request; slow requests get a longer, lower one."""

    def __init__(self):
        self.calls: list[tuple[str, str, str, str]] = []

    def synthesize(self, transcript: str, style: str, model: str, voice: str) -> bytes:
        self.calls.append((transcript, style, model, voice))
        slow = "slow" in style
        return tone_wav(seconds=0.8 if slow else 0.5, hz=330 if slow else 440)


def get_tts() -> TTSClient:
    provider = settings.TTS_PROVIDER
    if provider == "gemini":
        return GeminiTTS()
    if provider == "fake":
        return FakeTTS()
    raise RuntimeError(f"unknown TTS_PROVIDER {provider!r} (use 'gemini' or 'fake')")
