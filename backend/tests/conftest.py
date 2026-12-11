import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.catalog.models import Category, Word


@pytest.fixture
def category(db):
    return Category.objects.create(name="Chemistry", slug="chemistry")


@pytest.fixture
def make_word(category):
    def _make(slug="enzyme", **overrides):
        fields = {
            "text": slug,
            "slug": slug,
            "category": category,
            "ipa": "/ˈɛn.zaɪm/",
            "respelling": "EN-zime",
            "definition": "A protein that speeds up a chemical reaction.",
            "example_sentence": "The enzyme breaks down starch.",
            "difficulty": 1,
        }
        fields.update(overrides)
        return Word.objects.create(**fields)

    return _make


@pytest.fixture
def word(make_word):
    return make_word()


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username="ada", password="pw-for-tests")


@pytest.fixture
def now():
    return timezone.now()


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache; keep tests independent."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient

    return APIClient()
