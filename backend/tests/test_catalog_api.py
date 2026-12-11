import io
from pathlib import Path

import pytest
from django.core.management import call_command
from rest_framework.throttling import AnonRateThrottle

from apps.catalog.models import Category

pytestmark = pytest.mark.django_db

API = "/api/v1"
SCHEMA_FILE = Path(__file__).resolve().parent.parent / "openapi.yaml"


@pytest.fixture
def biology(db):
    return Category.objects.create(name="Biology", slug="biology")


@pytest.fixture
def catalog(make_word, category, biology):
    """Chemistry: isomer (2), catalyst (1), draft (unpublished). Biology: enzyme (1),
    chromosome (2)."""
    make_word(slug="isomer", difficulty=2, respelling="EYE-suh-mer", is_published=True)
    make_word(
        slug="catalyst",
        respelling="KAT-uh-list",
        definition="Speeds up a reaction without being used up.",
        is_published=True,
    )
    make_word(slug="draft", is_published=False)
    make_word(slug="enzyme", category=biology, is_published=True)
    make_word(
        slug="chromosome",
        category=biology,
        difficulty=2,
        respelling="KROH-muh-sohm",
        is_published=True,
    )


def slugs(response):
    body = response.json()
    return [w["slug"] for w in body.get("results", body)]


# --- Categories -------------------------------------------------------------


def test_categories_list_counts_only_published_words(api_client, catalog):
    Category.objects.create(name="Math", slug="math")

    response = api_client.get(f"{API}/categories/")

    assert response.status_code == 200
    assert response.json() == [
        {"name": "Biology", "slug": "biology", "word_count": 2},
        {"name": "Chemistry", "slug": "chemistry", "word_count": 2},
        {"name": "Math", "slug": "math", "word_count": 0},
    ]


def test_categories_have_no_detail_route(api_client, category):
    assert api_client.get(f"{API}/categories/chemistry/").status_code == 404


# --- Word list --------------------------------------------------------------


def test_words_list_hides_unpublished(api_client, catalog):
    response = api_client.get(f"{API}/words/")

    assert response.status_code == 200
    assert slugs(response) == ["catalyst", "chromosome", "enzyme", "isomer"]
    assert response.json()["count"] == 4


def test_word_list_item_shape(api_client, catalog):
    item = api_client.get(f"{API}/words/", {"search": "enzyme"}).json()["results"][0]
    assert item == {
        "slug": "enzyme",
        "text": "enzyme",
        "ipa": "/ˈɛn.zaɪm/",
        "respelling": "EN-zime",
        "difficulty": 1,
        "category": {"slug": "biology", "name": "Biology"},
    }


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"category": "biology"}, ["chromosome", "enzyme"]),
        ({"category": "astronomy"}, []),
        ({"difficulty": "2"}, ["chromosome", "isomer"]),
        ({"category": "chemistry", "difficulty": "1"}, ["catalyst"]),
        ({"search": "KROH"}, ["chromosome"]),  # respelling
        ({"search": "USED UP"}, ["catalyst"]),  # definition, case-insensitive
        ({"search": "zym"}, ["enzyme"]),  # text
        ({"search": "draft"}, []),  # unpublished stays hidden
        ({"category": "biology", "difficulty": "2", "search": "chrom"}, ["chromosome"]),
    ],
)
def test_word_filters(api_client, catalog, params, expected):
    response = api_client.get(f"{API}/words/", params)
    assert response.status_code == 200
    assert slugs(response) == expected


@pytest.mark.parametrize("difficulty", ["0", "4", "hard"])
def test_invalid_difficulty_is_400(api_client, catalog, difficulty):
    response = api_client.get(f"{API}/words/", {"difficulty": difficulty})
    assert response.status_code == 400
    assert "difficulty" in response.json()


def test_pagination(api_client, make_word):
    for i in range(25):
        make_word(slug=f"word-{i:02d}", is_published=True)

    page1 = api_client.get(f"{API}/words/").json()
    page2 = api_client.get(f"{API}/words/", {"page": 2}).json()

    assert page1["count"] == 25
    assert len(page1["results"]) == 20
    assert page1["next"].endswith("page=2")
    assert page1["previous"] is None
    assert len(page2["results"]) == 5
    assert page2["next"] is None
    assert api_client.get(f"{API}/words/", {"page": 3}).status_code == 404


def test_list_query_count_does_not_grow(api_client, make_word, django_assert_max_num_queries):
    for i in range(2):
        make_word(slug=f"a-{i}", is_published=True)
    with django_assert_max_num_queries(2):  # count + page
        api_client.get(f"{API}/words/")

    for i in range(10):
        make_word(slug=f"b-{i}", is_published=True)
    with django_assert_max_num_queries(2):
        api_client.get(f"{API}/words/")


# --- Word detail ------------------------------------------------------------


def test_word_detail(api_client, catalog):
    response = api_client.get(f"{API}/words/enzyme/")

    assert response.status_code == 200
    assert response.json() == {
        "slug": "enzyme",
        "text": "enzyme",
        "ipa": "/ˈɛn.zaɪm/",
        "respelling": "EN-zime",
        "difficulty": 1,
        "category": {"slug": "biology", "name": "Biology"},
        "definition": "A protein that speeds up a chemical reaction.",
        "example_sentence": "The enzyme breaks down starch.",
        "audio": {"normal": None, "slow": None},
    }


@pytest.mark.parametrize("slug", ["draft", "no-such-word"])
def test_unpublished_or_unknown_word_is_404(api_client, catalog, slug):
    assert api_client.get(f"{API}/words/{slug}/").status_code == 404


# --- Read-only, health, throttling -------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/words/"),
        ("put", "/words/enzyme/"),
        ("patch", "/words/enzyme/"),
        ("delete", "/words/enzyme/"),
        ("post", "/categories/"),
    ],
)
def test_catalog_is_read_only(api_client, catalog, method, path):
    response = getattr(api_client, method)(f"{API}{path}", {}, format="json")
    assert response.status_code == 405


def test_health_makes_no_queries(api_client, django_assert_num_queries):
    with django_assert_num_queries(0):
        response = api_client.get(f"{API}/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_anonymous_requests_are_throttled(api_client, catalog, monkeypatch):
    monkeypatch.setattr(AnonRateThrottle, "THROTTLE_RATES", {"anon": "2/min"})

    codes = [api_client.get(f"{API}/words/").status_code for _ in range(3)]

    assert codes == [200, 200, 429]


def test_health_is_not_throttled(api_client, monkeypatch):
    monkeypatch.setattr(AnonRateThrottle, "THROTTLE_RATES", {"anon": "1/min"})
    codes = {api_client.get(f"{API}/health/").status_code for _ in range(3)}
    assert codes == {200}


# --- Schema -----------------------------------------------------------------


def test_swagger_ui_and_schema_are_served(client):
    assert client.get(f"{API}/docs/").status_code == 200
    assert client.get(f"{API}/schema/").status_code == 200


def test_committed_schema_is_up_to_date():
    out = io.StringIO()
    call_command("spectacular", "--validate", "--fail-on-warn", stdout=out)
    committed = SCHEMA_FILE.read_text(encoding="utf-8")
    assert out.getvalue().splitlines() == committed.splitlines(), (
        "openapi.yaml is stale. Regenerate it with: uv run python manage.py spectacular "
        "--validate --fail-on-warn --file openapi.yaml"
    )
