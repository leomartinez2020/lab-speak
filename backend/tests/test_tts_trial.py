"""Tests for backend/scripts/tts_trial.py. A fake client stands in for Gemini."""

import base64
import importlib.util
import io
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "tts_trial.py"
spec = importlib.util.spec_from_file_location("tts_trial", SCRIPT)
tts_trial = importlib.util.module_from_spec(spec)
sys.modules["tts_trial"] = tts_trial  # dataclasses need the module registered
spec.loader.exec_module(tts_trial)

MODEL, VOICE = "test-model", "TestVoice"


def wav_bytes(frames=2400, rate=24_000, channels=1, width=2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.writeframes(b"\x00" * frames * channels * width)
    return buffer.getvalue()


class HttpError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class FakeClient:
    """Mimics client.interactions.create(); `script` maps transcripts to errors/bytes."""

    def __init__(self, responses=None, default=None):
        self.calls = []
        self.responses = {k: list(v) for k, v in (responses or {}).items()}
        self.default = wav_bytes() if default is None else default
        self.interactions = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        text = kwargs["input"][0]["content"][0]["text"]
        queue = self.responses.get(text)
        result = queue.pop(0) if queue else self.default
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(result)))


@pytest.fixture
def run(tmp_path):
    def _run(*args, client=None, sleep=None):
        argv = ["--model", MODEL, "--voice", VOICE, "--out", str(tmp_path), *args]
        return tts_trial.main(argv, client=client, sleep=sleep or (lambda s: None))

    return _run


@pytest.fixture
def folder(tmp_path):
    return tmp_path / f"{MODEL}_{VOICE}"


def wav_files(folder):
    return sorted(p.name for p in folder.glob("*.wav")) if folder.exists() else []


# --- dry run and full run ---------------------------------------------------


def test_dry_run_calls_nothing_and_writes_nothing(run, folder, capsys, monkeypatch):
    monkeypatch.setattr(tts_trial, "make_client", lambda: pytest.fail("client created"))

    assert run("--dry-run") == 0

    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("would")]
    assert len(lines) == 20
    assert not folder.exists()


def test_full_run_writes_20_valid_wavs(run, folder):
    client = FakeClient()

    assert run(client=client) == 0

    files = wav_files(folder)
    assert len(files) == 20
    assert "stoichiometry_normal.wav" in files and "hypothesis_slow.wav" in files
    for name in files:
        tts_trial.inspect_wav((folder / name).read_bytes())
    assert not list(folder.glob("*.tmp"))


def test_request_shape_matches_the_docs(run):
    client = FakeClient()
    run("--word", "enzyme", client=client)

    normal, slow = client.calls
    for call in (normal, slow):
        assert call["model"] == MODEL
        assert call["response_format"] == {"type": "audio"}
        assert call["generation_config"] == {"speech_config": [{"voice": VOICE}]}
        (turn,) = call["input"]
        assert turn["type"] == "user_input"
        (content,) = turn["content"]
        assert content["type"] == "text"
        assert content["text"] == "enzyme"  # transcript only, no instructions
        assert content["annotations"][0]["type"] == "speech_metadata"
    assert "slow" not in normal["input"][0]["content"][0]["annotations"][0]["style"]
    assert "slow" in slow["input"][0]["content"][0]["annotations"][0]["style"]


# --- skipping ---------------------------------------------------------------


def test_existing_valid_files_are_skipped(run, folder):
    run(client=FakeClient())
    client = FakeClient()

    assert run(client=client) == 0
    assert client.calls == []


def test_force_regenerates(run, folder):
    run(client=FakeClient())
    client = FakeClient()

    run("--force", client=client)
    assert len(client.calls) == 20


def test_corrupt_existing_file_is_regenerated(run, folder):
    run(client=FakeClient())
    (folder / "cache_normal.wav").write_bytes(b"not audio")
    client = FakeClient()

    assert run(client=client) == 0
    assert len(client.calls) == 1
    tts_trial.inspect_wav((folder / "cache_normal.wav").read_bytes())


# --- failures ---------------------------------------------------------------


def test_one_failure_does_not_stop_the_batch(run, folder):
    client = FakeClient({"schema": [HttpError(400)]})

    assert run(client=client) == 1
    files = wav_files(folder)
    assert len(files) == 19
    assert "schema_normal.wav" not in files and "schema_slow.wav" in files


@pytest.mark.parametrize(
    "bad_audio",
    [b"", b"RIFF-not-really-a-wav", wav_bytes(frames=0)],
    ids=["empty", "garbage", "zero-frames"],
)
def test_invalid_audio_is_a_failure_and_not_written(run, folder, bad_audio):
    client = FakeClient({"cache": [bad_audio]})

    assert run("--word", "cache", client=client) == 1
    assert wav_files(folder) == ["cache_slow.wav"]


def test_unexpected_format_warns_but_passes(run, capsys):
    client = FakeClient(default=wav_bytes(rate=16_000))
    assert run("--word", "cache", client=client) == 0
    assert "WARNING: expected 24000 Hz" in capsys.readouterr().out


# --- retries ----------------------------------------------------------------


def test_429_is_retried_then_succeeds(run, folder):
    sleeps = []
    client = FakeClient({"cache": [HttpError(429), HttpError(503)]})

    assert run("--word", "cache", client=client, sleep=sleeps.append) == 0
    assert sleeps == [1, 2]
    assert len(client.calls) == 4  # 3 for normal, 1 for slow


def test_400_is_not_retried(run):
    sleeps = []
    client = FakeClient({"cache": [HttpError(400)]})

    assert run("--word", "cache", client=client, sleep=sleeps.append) == 1
    assert sleeps == []


def test_persistent_5xx_gives_up_after_retries(run, folder):
    sleeps = []
    client = FakeClient({"cache": [HttpError(500)] * 4})

    assert run("--word", "cache", client=client, sleep=sleeps.append) == 1
    assert sleeps == [1, 2, 4]
    assert wav_files(folder) == ["cache_slow.wav"]


def test_legacy_sdk_error_code_attribute_is_understood():
    error = Exception("x")
    error.code = 429
    assert tts_trial.is_retryable(error)


# --- respelling override ----------------------------------------------------


def test_text_override_writes_separate_file(run, folder):
    run("--word", "stoichiometry", client=FakeClient())
    client = FakeClient()

    assert run("--word", "stoichiometry", "--text", "stoy-kee-AH-muh-tree", client=client) == 0

    assert [c["input"][0]["content"][0]["text"] for c in client.calls] == [
        "stoy-kee-AH-muh-tree"
    ] * 2
    assert "stoichiometry_normal_text-stoy-kee-ah-muh-tree.wav" in wav_files(folder)
    assert "stoichiometry_normal.wav" in wav_files(folder)  # original kept


def test_text_without_word_is_a_usage_error(run):
    with pytest.raises(SystemExit) as excinfo:
        run("--text", "SKEE-muh", client=FakeClient())
    assert excinfo.value.code == 2


# --- live (opt-in: uv run pytest -m live) ------------------------------------


@pytest.mark.live
def test_live_gemini_generates_one_valid_wav(tmp_path):
    from dotenv import load_dotenv

    load_dotenv(tts_trial.REPO_ROOT / ".env", override=False)
    import os

    model = os.getenv("GEMINI_TTS_MODEL") or "gemini-3.8-flash-tts"
    voice = os.getenv("GEMINI_TTS_VOICE") or "Iapetus"
    audio = tts_trial.synthesize_with_retry(
        tts_trial.make_client(), "enzyme", tts_trial.STYLES["normal"], model, voice
    )
    info = tts_trial.inspect_wav(audio)
    assert info.seconds > 0.2
    (tmp_path / "enzyme_normal.wav").write_bytes(audio)
