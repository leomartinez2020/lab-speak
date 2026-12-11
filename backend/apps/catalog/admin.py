from django import forms
from django.contrib import admin, messages
from django.db.models import Count
from django.utils import timezone

from .models import Category, Word

PUBLISH_NEEDS_SOURCE = (
    "Check the IPA against a dictionary and fill in the source note before publishing."
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "word_count"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_word_count=Count("words"))

    @admin.display(description="Words", ordering="_word_count")
    def word_count(self, obj):
        return obj._word_count


class WordAdminForm(forms.ModelForm):
    class Meta:
        model = Word
        fields = [
            "text",
            "slug",
            "category",
            "difficulty",
            "ipa",
            "respelling",
            "tts_text",
            "source_note",
            "definition",
            "example_sentence",
            "is_published",
        ]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_published") and not (cleaned.get("source_note") or "").strip():
            self.add_error("is_published", PUBLISH_NEEDS_SOURCE)
        return cleaned


class HasSourceNoteFilter(admin.SimpleListFilter):
    title = "IPA checked"
    parameter_name = "checked"

    def lookups(self, request, model_admin):
        return [("yes", "Yes (has source note)"), ("no", "No")]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.exclude(source_note="")
        if self.value() == "no":
            return queryset.filter(source_note="")
        return queryset


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    form = WordAdminForm
    list_display = [
        "text",
        "category",
        "ipa",
        "respelling",
        "difficulty",
        "has_source_note",
        "is_published",
    ]
    list_filter = ["is_published", HasSourceNoteFilter, "category", "difficulty"]
    search_fields = ["text", "slug", "ipa", "respelling"]
    list_select_related = ["category"]
    prepopulated_fields = {"slug": ["text"]}
    readonly_fields = ["created_at", "updated_at"]
    actions = ["publish", "unpublish"]
    fieldsets = [
        ("Word", {"fields": ["text", "slug", "category", "difficulty"]}),
        (
            "Pronunciation",
            {
                "fields": ["ipa", "respelling", "tts_text", "source_note"],
                "description": "US English. Check the IPA against a dictionary and say "
                "where in the source note.",
            },
        ),
        ("Meaning", {"fields": ["definition", "example_sentence"]}),
        ("Publishing", {"fields": ["is_published", "created_at", "updated_at"]}),
    ]

    @admin.display(description="IPA checked", boolean=True)
    def has_source_note(self, obj):
        return bool(obj.source_note.strip())

    @admin.action(description="Publish selected words (only those with a source note)")
    def publish(self, request, queryset):
        unchecked = list(queryset.filter(source_note="").values_list("text", flat=True))
        count = queryset.exclude(source_note="").update(
            is_published=True, updated_at=timezone.now()
        )
        if count:
            self.message_user(request, f"Published {count} word(s).", messages.SUCCESS)
        if unchecked:
            self.message_user(
                request,
                f"Skipped {len(unchecked)} without a source note: {', '.join(unchecked)}. "
                + PUBLISH_NEEDS_SOURCE,
                messages.WARNING,
            )

    @admin.action(description="Unpublish selected words")
    def unpublish(self, request, queryset):
        count = queryset.update(is_published=False, updated_at=timezone.now())
        self.message_user(request, f"Unpublished {count} word(s).", messages.SUCCESS)
