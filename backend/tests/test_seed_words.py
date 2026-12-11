import copy
import json
from collections import Counter

import pytest
from django.core.management import CommandError, call_command

from apps.catalog.models import Category, Word
from apps.catalog.seeding import (
    DEFAULT_SEED_FILE,
    MIN_WORDS_PER_CATEGORY,
    SeedError,
    apply_seed,
    load_seed,
    validate_seed,
)

SPEC_CATEGORIES = {"chemistry", "biology", "computing", "math", "physics"}


@pytest.fixture
def seed():
    return load_seed(DEFAULT_SEED_FILE)


def seed_file(tmp_path, data):
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# --- The shipped seed file --------------------------------------------------


def test_shipped_seed_file_is_valid(seed):
    assert len(seed["words"]) == 30
    assert {c["slug"] for c in seed["categories"]} == SPEC_CATEGORIES
    per_category = Counter(w["category"] for w in seed["words"])
    assert all(n >= MIN_WORDS_PER_CATEGORY for n in per_category.values())


def test_shipped_seed_file_publishes_nothing(seed):
    assert all("is_published" not in w and "source_note" not in w for w in seed["words"])


def test_shipped_ipa_is_slash_delimited(seed):
    assert all(w["ipa"].startswith("/") and w["ipa"].endswith("/") for w in seed["words"])


# --- Seeding ----------------------------------------------------------------


@pytest.mark.django_db
def test_seed_creates_unpublished_words(seed):
    result = apply_seed(seed)

    assert result.created == 30
    assert result.categories_created == 5
    assert Word.objects.count() == 30
    assert not Word.objects.filter(is_published=True).exists()
    assert Word.objects.get(slug="enzyme").category.slug == "biology"


@pytest.mark.django_db
def test_seeding_twice_creates_no_duplicates(seed):
    apply_seed(seed)
    second = apply_seed(seed)

    assert (second.created, second.updated, second.unchanged) == (0, 0, 30)
    assert second.categories_created == 0
    assert Word.objects.count() == 30
    assert Category.objects.count() == 5


@pytest.mark.django_db
def test_seed_command_twice_creates_no_duplicates(capsys):
    call_command("seed_words")
    call_command("seed_words")

    out = capsys.readouterr().out
    assert "words: 30 created" in out
    assert "words: 0 created, 0 updated, 30 unchanged" in out
    assert Word.objects.count() == 30


@pytest.mark.django_db
def test_reseed_keeps_admin_edits(seed):
    apply_seed(seed)
    Word.objects.filter(slug="schema").update(
        ipa="/ˈskiː.mə/ (checked)", source_note="Merriam-Webster", is_published=True
    )

    apply_seed(seed)

    word = Word.objects.get(slug="schema")
    assert word.ipa == "/ˈskiː.mə/ (checked)"
    assert word.source_note == "Merriam-Webster"
    assert word.is_published is True


@pytest.mark.django_db
def test_update_overwrites_content_but_keeps_review_fields(seed):
    apply_seed(seed)
    Word.objects.filter(slug="schema").update(
        ipa="/wrong/", source_note="Merriam-Webster", is_published=True
    )

    result = apply_seed(seed, update=True)

    word = Word.objects.get(slug="schema")
    assert word.ipa == "/ˈskiː.mə/"
    assert word.source_note == "Merriam-Webster"
    assert word.is_published is True
    assert (result.created, result.updated, result.unchanged) == (0, 1, 29)


@pytest.mark.django_db
def test_dry_run_writes_nothing(capsys):
    call_command("seed_words", "--dry-run")

    assert "[dry run] would write: words: 30 created" in capsys.readouterr().out
    assert not Word.objects.exists()
    assert not Category.objects.exists()


# --- Validation -------------------------------------------------------------


def keep_only(data, category, count):
    """Trim one category down to `count` words."""
    kept = [w for w in data["words"] if w["category"] == category][:count]
    data["words"] = [w for w in data["words"] if w["category"] != category] + kept


def broken(seed, change):
    data = copy.deepcopy(seed)
    change(data)
    return data


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["words"][0].pop("ipa"), "missing 'ipa'"),
        (lambda d: d["words"][0].update(definition="  "), "missing 'definition'"),
        (lambda d: d["words"][1].update(slug=d["words"][0]["slug"]), "duplicate word slug"),
        (lambda d: d["words"][0].update(slug="Not A Slug"), "invalid slug"),
        (lambda d: d["words"][0].update(category="astronomy"), "unknown category"),
        (lambda d: d["words"][0].update(difficulty=4), "difficulty must be 1, 2 or 3"),
        (lambda d: d["words"][0].update(difficulty="2"), "difficulty must be 1, 2 or 3"),
        (lambda d: d.update(version=2), "unsupported version"),
        (lambda d: keep_only(d, "math", 4), "needs at least 5"),
    ],
)
def test_invalid_seed_is_rejected(seed, change, message):
    with pytest.raises(SeedError) as excinfo:
        validate_seed(broken(seed, change))
    assert any(message in error for error in excinfo.value.errors)


def test_every_error_is_reported(seed):
    def two_problems(d):
        d["words"][0].pop("ipa")
        d["words"][1]["difficulty"] = 0

    with pytest.raises(SeedError) as excinfo:
        validate_seed(broken(seed, two_problems))
    assert len(excinfo.value.errors) == 2


@pytest.mark.django_db
def test_invalid_file_writes_nothing(seed, tmp_path):
    def last_word_bad(d):
        d["words"][-1]["difficulty"] = 4

    path = seed_file(tmp_path, broken(seed, last_word_bad))

    with pytest.raises(CommandError, match="difficulty"):
        call_command("seed_words", "--file", str(path))
    assert not Word.objects.exists()
    assert not Category.objects.exists()


def test_unreadable_file_is_reported(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(SeedError, match="cannot read"):
        load_seed(path)
