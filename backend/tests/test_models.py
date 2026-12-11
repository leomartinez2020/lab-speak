import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.accounts.models import User
from apps.catalog.models import AudioAsset, Category, Word
from apps.practice.models import Attempt, Rating, ReviewState

pytestmark = pytest.mark.django_db

HASH_A = "a" * 64
HASH_B = "b" * 64


def assert_rejected(create):
    """The database must reject the row (constraint, not just validation)."""
    with pytest.raises(IntegrityError), transaction.atomic():
        create()


# --- User -------------------------------------------------------------------


def test_custom_user_model_is_active():
    assert get_user_model() is User
    assert User._meta.db_table == "accounts_user"


# --- Category ---------------------------------------------------------------


def test_category_slug_and_name_are_unique(category):
    assert_rejected(lambda: Category.objects.create(name="Other", slug="chemistry"))
    assert_rejected(lambda: Category.objects.create(name="Chemistry", slug="chem-2"))


# --- Word -------------------------------------------------------------------


def test_word_defaults(word):
    assert word.is_published is False
    assert word.tts_text == ""
    assert word.source_note == ""


def test_word_slug_is_unique(word, make_word):
    assert_rejected(lambda: make_word(slug="enzyme", text="Enzyme"))


@pytest.mark.parametrize("difficulty", [1, 2, 3])
def test_word_difficulty_in_range_is_accepted(make_word, difficulty):
    assert make_word(difficulty=difficulty).difficulty == difficulty


@pytest.mark.parametrize("difficulty", [0, 4])
def test_word_difficulty_out_of_range_is_rejected(make_word, difficulty):
    assert_rejected(lambda: make_word(difficulty=difficulty))


def test_transcript_falls_back_to_text(make_word):
    assert make_word(slug="cache").transcript == "cache"
    assert make_word(slug="schema", tts_text="SKEE-muh").transcript == "SKEE-muh"


def test_category_with_words_cannot_be_deleted(word, category):
    with pytest.raises(ProtectedError):
        category.delete()


# --- AudioAsset -------------------------------------------------------------


def make_asset(word, variant="normal", content_hash=HASH_A, **overrides):
    return AudioAsset.objects.create(
        word=word,
        variant=variant,
        voice="Iapetus",
        model="gemini-3.8-flash-tts",
        content_hash=content_hash,
        **overrides,
    )


def test_audio_asset_defaults_to_pending(word):
    assert make_asset(word).status == AudioAsset.Status.PENDING


def test_audio_asset_unique_on_word_variant_hash(word):
    make_asset(word)
    assert_rejected(lambda: make_asset(word))


def test_audio_asset_allows_other_hash_or_variant(word, make_word):
    make_asset(word)
    make_asset(word, content_hash=HASH_B)
    make_asset(word, variant="slow")
    make_asset(make_word(slug="cache"))
    assert AudioAsset.objects.count() == 4


def test_audio_choices_match_spec():
    assert AudioAsset.Variant.values == ["normal", "slow"]
    assert AudioAsset.Status.values == ["pending", "ready", "approved", "rejected", "failed"]


# --- Attempt / ReviewState --------------------------------------------------


def test_rating_choices_match_spec():
    assert Rating.values == ["again", "hard", "good"]


def test_review_state_defaults_to_box_1(user, word, now):
    assert ReviewState.objects.create(user=user, word=word, due_at=now).box == 1


def test_review_state_unique_per_user_and_word(user, word, now):
    ReviewState.objects.create(user=user, word=word, due_at=now)
    assert_rejected(lambda: ReviewState.objects.create(user=user, word=word, due_at=now))


def test_review_state_same_word_for_different_users(user, word, now):
    other = User.objects.create_user(username="grace", password="pw-for-tests")
    ReviewState.objects.create(user=user, word=word, due_at=now)
    ReviewState.objects.create(user=other, word=word, due_at=now)
    assert ReviewState.objects.filter(word=word).count() == 2


@pytest.mark.parametrize("box", [1, 5])
def test_review_state_box_in_range_is_accepted(user, word, now, box):
    assert ReviewState.objects.create(user=user, word=word, due_at=now, box=box).box == box


@pytest.mark.parametrize("box", [0, 6])
def test_review_state_box_out_of_range_is_rejected(user, word, now, box):
    assert_rejected(lambda: ReviewState.objects.create(user=user, word=word, due_at=now, box=box))


def test_deleting_word_cascades(user, word, now):
    make_asset(word)
    Attempt.objects.create(user=user, word=word, rating=Rating.GOOD)
    ReviewState.objects.create(user=user, word=word, due_at=now)

    word.delete()

    assert not AudioAsset.objects.exists()
    assert not Attempt.objects.exists()
    assert not ReviewState.objects.exists()
    assert not Word.objects.exists()


def test_deleting_user_cascades_to_their_progress(user, word, now):
    Attempt.objects.create(user=user, word=word, rating=Rating.AGAIN)
    ReviewState.objects.create(user=user, word=word, due_at=now)

    user.delete()

    assert not Attempt.objects.exists()
    assert not ReviewState.objects.exists()
    assert Word.objects.filter(pk=word.pk).exists()
