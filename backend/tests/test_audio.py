"""Audio generation, storage, admin approval and API URLs (spec sections 6-7).

Fake TTS and in-memory storage only: tests never call real Gemini or S3.
"""

import base64
from types import SimpleNamespace

import pytest
from botocore.stub import Stubber
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.catalog import audio
from apps.catalog.models import AudioAsset
from services import storage as storage_mod
from services import tts as tts_mod
from services.storage import MemoryStorage, S3Storage
from services.tts import FakeTTS, GeminiTTS, inspect_wav, tone_wav

MODEL, VOICE = "gemini-3.8-flash-tts", "Iapetus"


@pytest.fixture
def memory(monkeypatch):
    store = MemoryStorage()
    monkeypatch.setattr(storage_mod, "get_storage", lambda: store)
    monkeypatch.setattr("apps.catalog.serializers.get_storage", lambda: store)
    return store


@pytest.fixture
def fake_tts(monkeypatch):
    tts = FakeTTS()
    monkeypatch.setattr(tts_mod, "get_tts", lambda: tts)
    return tts


def generate(word, tts, store, **kwargs):
    return audio.generate_for_word(word, tts, store, model=MODEL, voice=VOICE, **kwargs)


# --- hashing and keys ---------------------------------------------------------


def test_content_hash_is_stable_and_sensitive_to_each_input():
    base = audio.content_hash("enzyme", "clear", VOICE, MODEL)
    assert base == audio.content_hash("enzyme", "clear", VOICE, MODEL)
    assert len(base) == 64
    changed = {
        audio.content_hash("EN-zime", "clear", VOICE, MODEL),
        audio.content_hash("enzyme", "slowly", VOICE, MODEL),
        audio.content_hash("enzyme", "clear", "Kore", MODEL),
        audio.content_hash("enzyme", "clear", VOICE, "other-model"),
    }
    assert base not in changed and len(changed) == 4


def test_s3_key_format_matches_spec():
    assert audio.s3_key("enzyme", "slow", "ab12") == "audio/enzyme/slow-ab12.wav"


def test_styles_keep_speed_out_of_the_transcript():
    assert set(audio.STYLES) == {"normal", "slow"}
    assert "slow" in audio.STYLES["slow"] and "slow" not in audio.STYLES["normal"]


# --- generation -----------------------------------------------------------------


def test_generates_two_ready_assets_and_uploads_wavs(word):
    tts, store = FakeTTS(), MemoryStorage()

    outcomes = generate(word, tts, store)

    assert [o.action for o in outcomes] == ["generated", "generated"]
    assets = AudioAsset.objects.filter(word=word)
    assert {a.variant for a in assets} == {"normal", "slow"}
    assert {a.status for a in assets} == {"ready"}
    for asset in assets:
        assert asset.s3_key == f"audio/enzyme/{asset.variant}-{asset.content_hash}.wav"
        assert (asset.voice, asset.model) == (VOICE, MODEL)
        data, content_type = store.objects[asset.s3_key]
        assert content_type == "audio/wav"
        inspect_wav(data)
    # transcript is only the word; speed lives in the style
    assert [(t, "slow" in s) for t, s, _, _ in tts.calls] == [("enzyme", False), ("enzyme", True)]


def test_second_run_skips_existing(word):
    tts, store = FakeTTS(), MemoryStorage()
    generate(word, tts, store)

    outcomes = generate(word, tts, store)

    assert [o.action for o in outcomes] == ["skipped", "skipped"]
    assert len(tts.calls) == 2
    assert AudioAsset.objects.count() == 2


@pytest.mark.parametrize("status", ["approved", "rejected"])
def test_reviewed_assets_are_skipped(word, status):
    tts, store = FakeTTS(), MemoryStorage()
    generate(word, tts, store)
    AudioAsset.objects.update(status=status)

    assert {o.action for o in generate(word, tts, store)} == {"skipped"}


def test_changing_tts_text_creates_new_assets_and_keeps_old(word):
    tts, store = FakeTTS(), MemoryStorage()
    generate(word, tts, store)
    word.tts_text = "EN-zime"
    word.save()

    outcomes = generate(word, tts, store)

    assert [o.action for o in outcomes] == ["generated", "generated"]
    assert AudioAsset.objects.count() == 4
    assert tts.calls[-1][0] == "EN-zime"


def test_force_regenerates_and_clears_approval(word):
    tts, store = FakeTTS(), MemoryStorage()
    generate(word, tts, store)
    AudioAsset.objects.update(status="approved")

    outcomes = generate(word, tts, store, force=True)

    assert [o.action for o in outcomes] == ["generated", "generated"]
    assert AudioAsset.objects.count() == 2
    assert set(AudioAsset.objects.values_list("status", flat=True)) == {"ready"}


@pytest.mark.parametrize("status", ["failed", "pending"])
def test_failed_or_pending_assets_are_retried(word, status):
    tts, store = FakeTTS(), MemoryStorage()
    generate(word, tts, store)
    AudioAsset.objects.update(status=status, error="boom")

    outcomes = generate(word, tts, store)

    assert [o.action for o in outcomes] == ["generated", "generated"]
    assert set(AudioAsset.objects.values_list("status", "error")) == {("ready", "")}


def test_dry_run_calls_nothing_and_writes_nothing(word):
    outcomes = generate(word, None, None, dry_run=True)

    assert [o.action for o in outcomes] == ["would-generate", "would-generate"]
    assert not AudioAsset.objects.exists()


class FailingTTS(FakeTTS):
    def __init__(self, fail_on, result=None):
        super().__init__()
        self.fail_on, self.result = fail_on, result

    def synthesize(self, transcript, style, model, voice):
        if transcript == self.fail_on:
            if self.result is not None:
                return self.result
            raise RuntimeError("TTS exploded")
        return super().synthesize(transcript, style, model, voice)


def test_failure_marks_asset_failed_and_other_words_continue(make_word, memory, monkeypatch):
    make_word(slug="enzyme")
    make_word(slug="cache")
    monkeypatch.setattr(tts_mod, "get_tts", lambda: FailingTTS("cache"))

    with pytest.raises(CommandError, match="2 failed"):
        call_command("generate_audio")

    failed = AudioAsset.objects.filter(word__slug="cache")
    assert set(failed.values_list("status", flat=True)) == {"failed"}
    assert all("TTS exploded" in a.error for a in failed)
    assert set(AudioAsset.objects.filter(word__slug="enzyme").values_list("status", flat=True)) == {
        "ready"
    }
    assert not any("cache" in key for key in memory.objects)


@pytest.mark.parametrize("bad", [b"", b"not a wav"], ids=["empty", "garbage"])
def test_invalid_wav_is_a_failure_and_not_uploaded(word, bad):
    store = MemoryStorage()
    outcomes = generate(word, FailingTTS("enzyme", result=bad), store)

    assert {o.action for o in outcomes} == {"failed"}
    assert store.objects == {}


def test_command_filters_by_word_and_category(make_word, biology_word, memory, fake_tts, capsys):
    make_word(slug="enzyme")
    make_word(slug="cache")

    call_command("generate_audio", "--word", "cache")
    assert set(AudioAsset.objects.values_list("word__slug", flat=True)) == {"cache"}

    call_command("generate_audio", "--category", "biology")
    assert set(AudioAsset.objects.values_list("word__slug", flat=True)) == {"cache", "chromosome"}
    assert "2 generated" in capsys.readouterr().out


def test_command_dry_run_creates_no_services(word, monkeypatch, capsys):
    monkeypatch.setattr(tts_mod, "get_tts", lambda: pytest.fail("tts created"))
    monkeypatch.setattr(storage_mod, "get_storage", lambda: pytest.fail("storage created"))

    call_command("generate_audio", "--dry-run")

    assert "2 would-generate" in capsys.readouterr().out
    assert not AudioAsset.objects.exists()


def test_command_unknown_word_errors(db):
    with pytest.raises(CommandError, match="No words match"):
        call_command("generate_audio", "--word", "nope")


@pytest.fixture
def biology_word(make_word):
    from apps.catalog.models import Category

    biology = Category.objects.create(name="Biology", slug="biology")
    return make_word(slug="chromosome", category=biology)


# --- Gemini client: request shape and retries (fake interactions client) ----------


class HttpError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class FakeInteractions:
    def __init__(self, *results):
        self.results, self.calls = list(results), []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        result = self.results.pop(0) if self.results else tone_wav()
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(result)))


def gemini(*results):
    interactions = FakeInteractions(*results)
    sleeps = []
    client = GeminiTTS(client=SimpleNamespace(interactions=interactions), sleep=sleeps.append)
    return client, interactions, sleeps


def test_gemini_request_shape():
    client, interactions, _ = gemini()
    inspect_wav(client.synthesize("enzyme", "speaking slowly", MODEL, VOICE))

    (call,) = interactions.calls
    assert call["model"] == MODEL
    assert call["response_format"] == {"type": "audio"}
    assert call["generation_config"] == {"speech_config": [{"voice": VOICE}]}
    content = call["input"][0]["content"][0]
    assert content["text"] == "enzyme"
    assert content["annotations"] == [{"type": "speech_metadata", "style": "speaking slowly"}]


def test_gemini_retries_429_then_succeeds():
    client, interactions, sleeps = gemini(HttpError(429), HttpError(503))
    inspect_wav(client.synthesize("enzyme", "s", MODEL, VOICE))
    assert sleeps == [1, 2] and len(interactions.calls) == 3


def test_gemini_does_not_retry_400():
    client, _, sleeps = gemini(HttpError(400))
    with pytest.raises(HttpError):
        client.synthesize("enzyme", "s", MODEL, VOICE)
    assert sleeps == []


def test_gemini_gives_up_after_three_retries():
    client, interactions, sleeps = gemini(*[HttpError(500)] * 4)
    with pytest.raises(HttpError):
        client.synthesize("enzyme", "s", MODEL, VOICE)
    assert sleeps == [1, 2, 4] and len(interactions.calls) == 4


class SdkTimeoutError(Exception):
    """Like the SDK's APITimeoutError: no status code, the httpx error as its cause."""


def sdk_timeout():
    import httpx

    try:
        raise httpx.ReadTimeout("timed out")
    except httpx.ReadTimeout as cause:
        try:
            raise SdkTimeoutError("Request timed out.") from cause
        except SdkTimeoutError as error:
            return error


def test_gemini_client_sets_a_request_timeout(monkeypatch):
    from google import genai

    seen = {}
    monkeypatch.setattr(genai, "Client", lambda **kwargs: seen.update(kwargs) or object())
    GeminiTTS()
    assert seen["http_options"] == {"api_version": "v1beta", "timeout": 90_000}


def test_gemini_retries_a_wrapped_timeout_then_succeeds():
    client, interactions, sleeps = gemini(sdk_timeout())
    inspect_wav(client.synthesize("enzyme", "s", MODEL, VOICE))
    assert sleeps == [1] and len(interactions.calls) == 2


def test_gemini_does_not_retry_unrelated_errors_without_status():
    client, _, sleeps = gemini(ValueError("bad input"))
    with pytest.raises(ValueError):
        client.synthesize("enzyme", "s", MODEL, VOICE)
    assert sleeps == []


def test_repeated_timeouts_mark_the_asset_failed_and_the_run_continues(word):
    client, interactions, sleeps = gemini(*[sdk_timeout() for _ in range(4)])
    store = MemoryStorage()

    outcomes = generate(word, client, store)

    # normal: 4 timed-out attempts, then failed; slow: the next call succeeds.
    assert sleeps == [1, 2, 4] and len(interactions.calls) == 5
    assert [o.action for o in outcomes] == ["failed", "generated"]
    failed = AudioAsset.objects.get(word=word, variant="normal")
    assert failed.status == "failed" and "timed out" in failed.error


# --- S3 storage (botocore Stubber, no network) ------------------------------------


@pytest.fixture
def s3():
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id="AKIATEST",
        aws_secret_access_key="test-secret",
        config=Config(signature_version="s3v4"),
    )
    return S3Storage("labspeak-audio-test", "us-east-1", client=client), client


def test_s3_put_sends_bucket_key_and_content_type(s3):
    storage, client = s3
    with Stubber(client) as stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": "labspeak-audio-test",
                "Key": "audio/enzyme/normal-x.wav",
                "Body": b"RIFF",
                "ContentType": "audio/wav",
            },
        )
        storage.put("audio/enzyme/normal-x.wav", b"RIFF", "audio/wav")
        stub.assert_no_pending_responses()


def test_s3_exists(s3):
    storage, client = s3
    with Stubber(client) as stub:
        stub.add_response("head_object", {}, {"Bucket": "labspeak-audio-test", "Key": "a"})
        stub.add_client_error("head_object", "404", http_status_code=404)
        assert storage.exists("a") is True
        assert storage.exists("b") is False


def test_s3_presigned_url_expires_in_15_minutes(s3):
    storage, _ = s3
    url = storage.url("audio/enzyme/normal-x.wav")
    assert "labspeak-audio-test" in url
    assert "audio/enzyme/normal-x.wav" in url
    assert "X-Amz-Expires=900" in url
    assert "X-Amz-Signature=" in url


# --- one approved asset per variant (database rule) ---------------------------------


def test_two_approved_assets_for_one_variant_are_rejected_by_the_db(word):
    common = {"word": word, "variant": "normal", "voice": VOICE, "model": MODEL}
    AudioAsset.objects.create(content_hash="a" * 64, status="approved", **common)
    AudioAsset.objects.create(content_hash="b" * 64, status="ready", **common)
    with pytest.raises(IntegrityError), transaction.atomic():
        AudioAsset.objects.create(content_hash="c" * 64, status="approved", **common)


# --- admin approval ---------------------------------------------------------------


@pytest.fixture
def generated(word, memory):
    generate(word, FakeTTS(), memory)
    return {a.variant: a for a in AudioAsset.objects.filter(word=word)}


def post_action(admin_client, action, assets):
    return admin_client.post(
        reverse("admin:catalog_audioasset_changelist"),
        {"action": action, "_selected_action": [a.pk for a in assets]},
        follow=True,
    )


def test_audio_changelist_shows_players_and_ipa(admin_client, generated):
    response = admin_client.get(reverse("admin:catalog_audioasset_changelist"))
    html = response.content.decode()
    assert response.status_code == 200
    assert html.count("<audio controls") == 2
    assert "/ˈɛn.zaɪm/" in html


def test_word_change_page_shows_audio_inline(admin_client, generated, word):
    response = admin_client.get(reverse("admin:catalog_word_change", args=[word.pk]))
    assert response.content.decode().count("<audio controls") == 2


def test_approve_and_reject_actions(admin_client, generated):
    post_action(admin_client, "approve", [generated["normal"]])
    post_action(admin_client, "reject", [generated["slow"]])

    for asset in generated.values():
        asset.refresh_from_db()
    assert generated["normal"].status == "approved"
    assert generated["slow"].status == "rejected"


def test_approving_a_new_asset_replaces_the_old_approval(admin_client, generated, word, memory):
    old = generated["normal"]
    post_action(admin_client, "approve", [old])
    word.tts_text = "EN-zime"
    word.save()
    generate(word, FakeTTS(), memory)
    new = AudioAsset.objects.get(word=word, variant="normal", status="ready")

    post_action(admin_client, "approve", [new])

    old.refresh_from_db()
    new.refresh_from_db()
    assert (old.status, new.status) == ("ready", "approved")


def test_failed_assets_cannot_be_approved(admin_client, generated):
    asset = generated["normal"]
    AudioAsset.objects.filter(pk=asset.pk).update(status="failed")

    post_action(admin_client, "approve", [asset])

    asset.refresh_from_db()
    assert asset.status == "failed"


def test_audio_cannot_be_added_in_admin(admin_client, db):
    assert admin_client.get(reverse("admin:catalog_audioasset_add")).status_code == 403


# --- API: presigned URLs for approved audio only -------------------------------------


def test_detail_returns_urls_only_for_approved_audio(api_client, generated, word):
    word.is_published = True
    word.source_note = "Merriam-Webster"
    word.save()
    AudioAsset.objects.filter(pk=generated["normal"].pk).update(status="approved")

    body = api_client.get(f"/api/v1/words/{word.slug}/").json()

    assert body["audio"]["normal"].startswith("https://memory.invalid/audio/enzyme/normal-")
    assert "expires=900" in body["audio"]["normal"]
    assert body["audio"]["slow"] is None  # ready, not approved


@pytest.mark.parametrize("status", ["ready", "rejected", "failed", "pending"])
def test_unapproved_audio_is_never_returned(api_client, generated, word, status):
    word.is_published = True
    word.save()
    AudioAsset.objects.update(status=status)

    body = api_client.get(f"/api/v1/words/{word.slug}/").json()
    assert body["audio"] == {"normal": None, "slow": None}


def test_detail_query_count_is_bounded(api_client, generated, word, django_assert_max_num_queries):
    word.is_published = True
    word.save()
    AudioAsset.objects.update(status="approved")
    with django_assert_max_num_queries(2):  # word + approved audio
        api_client.get(f"/api/v1/words/{word.slug}/")


# --- local dev audio view -------------------------------------------------------------


def test_dev_audio_is_served_only_in_debug(client, settings, tmp_path):
    from services.storage import LocalFakeStorage

    settings.LOCAL_AUDIO_ROOT = tmp_path
    LocalFakeStorage(tmp_path).put("audio/enzyme/normal-x.wav", tone_wav(), "audio/wav")

    settings.DEBUG = False
    assert client.get("/dev-audio/audio/enzyme/normal-x.wav").status_code == 404

    settings.DEBUG = True
    response = client.get("/dev-audio/audio/enzyme/normal-x.wav")
    assert response.status_code == 200
    assert response["Content-Type"] == "audio/wav"
    assert client.get("/dev-audio/../secrets.txt").status_code == 404


def test_local_fake_storage_refuses_path_escape(tmp_path):
    from services.storage import LocalFakeStorage

    with pytest.raises(ValueError):
        LocalFakeStorage(tmp_path).path("../outside.wav")
