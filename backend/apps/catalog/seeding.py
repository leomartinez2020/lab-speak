"""Load the versioned word seed file into the catalog (spec section 11).

The file is validated in full before anything is written. Seeding is
idempotent: existing words are matched by slug and left alone unless
`update=True`, and even then `is_published` and `source_note` are kept,
because those record a human's review.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from django.db import transaction
from django.utils.text import slugify

from .models import Category, Word

SUPPORTED_VERSIONS = {1}
MIN_WORDS_PER_CATEGORY = 5
DEFAULT_SEED_FILE = Path(__file__).resolve().parent / "seed" / "words_v1.json"

CATEGORY_FIELDS = ("name", "slug")
WORD_FIELDS = (
    "text",
    "slug",
    "category",
    "ipa",
    "respelling",
    "definition",
    "example_sentence",
    "difficulty",
)
# Fields copied onto Word. `category` is resolved to an object separately.
CONTENT_FIELDS = (
    "text",
    "ipa",
    "respelling",
    "definition",
    "example_sentence",
    "difficulty",
    "tts_text",
)


class SeedError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Invalid seed file:\n" + "\n".join(f"  - {e}" for e in errors))


@dataclass
class SeedResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    categories_created: int = 0
    created_slugs: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"words: {self.created} created, {self.updated} updated, "
            f"{self.unchanged} unchanged; categories: {self.categories_created} created"
        )


def load_seed(path: Path = DEFAULT_SEED_FILE) -> dict:
    """Read and validate a seed file. Raises SeedError listing every problem."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SeedError([f"cannot read {path}: {error}"]) from error
    validate_seed(data)
    return data


def validate_seed(data: dict) -> None:
    errors: list[str] = []

    if data.get("version") not in SUPPORTED_VERSIONS:
        errors.append(f"unsupported version {data.get('version')!r}")

    categories = data.get("categories") or []
    words = data.get("words") or []
    if not categories:
        errors.append("no categories")
    if not words:
        errors.append("no words")

    category_slugs: set[str] = set()
    for i, category in enumerate(categories):
        where = f"categories[{i}]"
        errors += _missing(category, CATEGORY_FIELDS, where)
        slug = category.get("slug", "")
        if slug and slug != slugify(slug):
            errors.append(f"{where}: invalid slug {slug!r}")
        if slug in category_slugs:
            errors.append(f"{where}: duplicate category slug {slug!r}")
        category_slugs.add(slug)

    word_slugs: set[str] = set()
    per_category = dict.fromkeys(category_slugs, 0)
    for i, word in enumerate(words):
        where = f"words[{i}] ({word.get('slug') or word.get('text') or '?'})"
        errors += _missing(word, WORD_FIELDS, where)
        slug = word.get("slug", "")
        if slug and slug != slugify(slug):
            errors.append(f"{where}: invalid slug {slug!r}")
        if slug and slug in word_slugs:
            errors.append(f"{where}: duplicate word slug {slug!r}")
        word_slugs.add(slug)
        category = word.get("category")
        if category and category not in category_slugs:
            errors.append(f"{where}: unknown category {category!r}")
        elif category:
            per_category[category] += 1
        difficulty = word.get("difficulty")
        if difficulty is not None and (
            not isinstance(difficulty, int)
            or isinstance(difficulty, bool)
            or not 1 <= difficulty <= 3
        ):
            errors.append(f"{where}: difficulty must be 1, 2 or 3, got {difficulty!r}")
        if not isinstance(word.get("tts_text", ""), str):
            errors.append(f"{where}: tts_text must be a string")

    for slug, count in per_category.items():
        if count < MIN_WORDS_PER_CATEGORY:
            errors.append(
                f"category {slug!r} has {count} words, needs at least {MIN_WORDS_PER_CATEGORY}"
            )

    if errors:
        raise SeedError(errors)


def _missing(item: dict, required: tuple[str, ...], where: str) -> list[str]:
    return [
        f"{where}: missing {name!r}"
        for name in required
        if item.get(name) is None or (isinstance(item.get(name), str) and not item[name].strip())
    ]


@transaction.atomic
def apply_seed(data: dict, *, update: bool = False, dry_run: bool = False) -> SeedResult:
    """Write a validated seed to the database. With dry_run, roll everything back."""
    validate_seed(data)
    result = SeedResult()

    categories: dict[str, Category] = {}
    for item in data["categories"]:
        category, created = Category.objects.get_or_create(
            slug=item["slug"], defaults={"name": item["name"]}
        )
        if not created and update and category.name != item["name"]:
            category.name = item["name"]
            category.save(update_fields=["name"])
        result.categories_created += created
        categories[item["slug"]] = category

    for item in data["words"]:
        values = {name: item.get(name, "") for name in CONTENT_FIELDS}
        values["category"] = categories[item["category"]]
        word = Word.objects.filter(slug=item["slug"]).first()

        if word is None:
            Word.objects.create(slug=item["slug"], is_published=False, **values)
            result.created += 1
            result.created_slugs.append(item["slug"])
            continue

        changed = [name for name, value in values.items() if getattr(word, name) != value]
        if update and changed:
            for name in changed:
                setattr(word, name, values[name])
            word.save(update_fields=[*changed, "updated_at"])
            result.updated += 1
        else:
            result.unchanged += 1

    if dry_run:
        transaction.set_rollback(True)
    return result
