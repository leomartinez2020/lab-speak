import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from apps.catalog.models import Word

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:catalog_word_changelist",
        "admin:catalog_word_add",
        "admin:catalog_category_changelist",
        "admin:catalog_category_add",
        "admin:accounts_user_changelist",
    ],
)
def test_admin_pages_load(admin_client, url_name):
    assert admin_client.get(reverse(url_name)).status_code == 200


def test_change_pages_load(admin_client, word):
    assert admin_client.get(reverse("admin:catalog_word_change", args=[word.pk])).status_code == 200
    url = reverse("admin:catalog_category_change", args=[word.category.pk])
    assert admin_client.get(url).status_code == 200


def test_word_list_filters_and_search(admin_client, make_word):
    make_word(slug="cache", source_note="Merriam-Webster")
    make_word(slug="schema")
    url = reverse("admin:catalog_word_changelist")

    for query in (
        {"checked": "yes"},
        {"checked": "no"},
        {"q": "cache"},
        {"is_published__exact": "0"},
    ):
        assert admin_client.get(url, query).status_code == 200
    checked = admin_client.get(url, {"checked": "yes"}).context["cl"].result_list
    assert [w.slug for w in checked] == ["cache"]


def word_form(category, **overrides):
    data = {
        "text": "isomer",
        "slug": "isomer",
        "category": category.pk,
        "difficulty": 2,
        "ipa": "/ˈaɪ.sə.mɚ/",
        "respelling": "EYE-suh-mer",
        "tts_text": "",
        "source_note": "",
        "definition": "A compound with the same formula but a different structure.",
        "example_sentence": "Glucose and fructose are isomers.",
        # Management form of the read-only audio inline, as a browser would send it.
        "audio_assets-TOTAL_FORMS": "0",
        "audio_assets-INITIAL_FORMS": "0",
        "audio_assets-MIN_NUM_FORMS": "0",
        "audio_assets-MAX_NUM_FORMS": "1000",
    }
    data.update(overrides)
    return data


def test_add_word_through_admin(admin_client, category):
    response = admin_client.post(reverse("admin:catalog_word_add"), word_form(category))

    assert response.status_code == 302
    word = Word.objects.get(slug="isomer")
    assert word.ipa == "/ˈaɪ.sə.mɚ/"
    assert word.is_published is False


def test_form_refuses_publishing_without_source_note(admin_client, category):
    response = admin_client.post(
        reverse("admin:catalog_word_add"), word_form(category, is_published="on")
    )

    assert response.status_code == 200  # form redisplayed with an error
    assert "source note" in response.context["adminform"].form.errors["is_published"][0]
    assert not Word.objects.exists()


def test_form_allows_publishing_with_source_note(admin_client, category):
    data = word_form(category, is_published="on", source_note="Merriam-Webster, checked")
    response = admin_client.post(reverse("admin:catalog_word_add"), data)

    assert response.status_code == 302
    assert Word.objects.get(slug="isomer").is_published is True


def test_publish_action_skips_words_without_source_note(admin_client, make_word):
    checked = make_word(slug="cache", source_note="Merriam-Webster")
    unchecked = make_word(slug="schema")

    response = admin_client.post(
        reverse("admin:catalog_word_changelist"),
        {"action": "publish", "_selected_action": [checked.pk, unchecked.pk]},
        follow=True,
    )

    checked.refresh_from_db()
    unchecked.refresh_from_db()
    assert checked.is_published is True
    assert unchecked.is_published is False
    texts = [str(m) for m in get_messages(response.wsgi_request)]
    assert any("Skipped 1" in t and "schema" in t for t in texts)


def test_unpublish_action(admin_client, make_word):
    word = make_word(slug="cache", source_note="Merriam-Webster", is_published=True)

    admin_client.post(
        reverse("admin:catalog_word_changelist"),
        {"action": "unpublish", "_selected_action": [word.pk]},
    )

    word.refresh_from_db()
    assert word.is_published is False
