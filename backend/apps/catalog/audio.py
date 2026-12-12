"""Reference-audio generation (spec section 7).

For each word and variant: build the transcript and style, hash them with the voice
and model, and skip if that exact asset already exists. Otherwise synthesize, check
the WAV, upload it, and mark the asset ready for human review. One failure never
stops the batch.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .models import AudioAsset, Word

# Tone and speed go in the style annotation, never in the transcript (spec section 7).
STYLES = {
    AudioAsset.Variant.NORMAL: "clear and neutral, like a dictionary pronunciation",
    AudioAsset.Variant.SLOW: "clear and neutral, speaking slowly",
}
CONTENT_TYPE = "audio/wav"
# A finished asset with one of these statuses is not regenerated without --force.
DONE_STATUSES = {AudioAsset.Status.READY, AudioAsset.Status.APPROVED, AudioAsset.Status.REJECTED}


def content_hash(transcript: str, style: str, voice: str, model: str) -> str:
    payload = json.dumps(
        {"transcript": transcript, "style": style, "voice": voice, "model": model},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def s3_key(word_slug: str, variant: str, digest: str) -> str:
    return f"audio/{word_slug}/{variant}-{digest}.wav"


@dataclass
class Outcome:
    word: str
    variant: str
    action: str  # generated | skipped | failed | would-generate
    key: str
    detail: str = ""


def generate_for_word(
    word: Word, tts, storage, *, model: str, voice: str, force=False, dry_run=False
) -> list[Outcome]:
    from services.tts import inspect_wav

    outcomes = []
    for variant, style in STYLES.items():
        transcript = word.transcript
        digest = content_hash(transcript, style, voice, model)
        key = s3_key(word.slug, variant, digest)
        asset = AudioAsset.objects.filter(word=word, variant=variant, content_hash=digest).first()

        if asset and asset.status in DONE_STATUSES and not force:
            outcomes.append(Outcome(word.slug, variant, "skipped", key, asset.status))
            continue
        if dry_run:
            outcomes.append(Outcome(word.slug, variant, "would-generate", key, repr(transcript)))
            continue

        if asset is None:
            asset = AudioAsset.objects.create(
                word=word,
                variant=variant,
                voice=voice,
                model=model,
                content_hash=digest,
                s3_key=key,
                status=AudioAsset.Status.PENDING,
            )
        else:
            # Regenerating replaces the recording, so any earlier approval no longer applies.
            asset.status, asset.error, asset.s3_key = AudioAsset.Status.PENDING, "", key
            asset.save(update_fields=["status", "error", "s3_key", "updated_at"])

        try:
            audio = tts.synthesize(transcript, style, model, voice)
            info = inspect_wav(audio)
            storage.put(key, audio, CONTENT_TYPE)
        except Exception as error:  # one failure must not stop the batch
            asset.status = AudioAsset.Status.FAILED
            asset.error = f"{type(error).__name__}: {error}"[:2000]
            asset.save(update_fields=["status", "error", "updated_at"])
            outcomes.append(Outcome(word.slug, variant, "failed", key, asset.error))
            continue

        asset.status = AudioAsset.Status.READY
        asset.save(update_fields=["status", "updated_at"])
        outcomes.append(Outcome(word.slug, variant, "generated", key, f"{info.seconds:.1f}s"))
    return outcomes
