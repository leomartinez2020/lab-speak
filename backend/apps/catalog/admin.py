from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.html import format_html

from .models import AudioAsset, Category, Word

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


def audio_player(asset: AudioAsset) -> str:
    """An inline player with a fresh (presigned) URL, for assets that have a file."""
    if asset.status in {AudioAsset.Status.PENDING, AudioAsset.Status.FAILED} or not asset.s3_key:
        return "—"
    from services.storage import get_storage

    try:
        url = get_storage().url(asset.s3_key)
    except Exception as error:  # misconfigured storage must not break the admin page
        return f"(cannot play: {type(error).__name__})"
    return format_html('<audio controls preload="none" src="{}"></audio>', url)


class AudioAssetInline(admin.TabularInline):
    model = AudioAsset
    extra = 0
    can_delete = False
    fields = ["variant", "player", "status", "voice", "model", "created_at", "error"]
    readonly_fields = fields
    ordering = ["variant", "-created_at"]
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Listen")
    def player(self, obj):
        return audio_player(obj)


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    form = WordAdminForm
    inlines = [AudioAssetInline]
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


@admin.register(AudioAsset)
class AudioAssetAdmin(admin.ModelAdmin):
    """Review generated audio next to the IPA, then approve or reject it (spec section 7)."""

    list_display = [
        "word",
        "word_ipa",
        "word_respelling",
        "variant",
        "player",
        "status",
        "voice",
        "model",
        "created_at",
    ]
    list_filter = ["status", "variant", "word__category", "voice", "model"]
    search_fields = ["word__text", "word__slug"]
    list_select_related = ["word"]
    ordering = ["word__text", "variant", "-created_at"]
    actions = ["approve", "reject"]
    # Status changes only through the actions, which keep one approved asset per variant.
    readonly_fields = [
        "word",
        "variant",
        "player",
        "status",
        "voice",
        "model",
        "s3_key",
        "content_hash",
        "error",
        "created_at",
        "updated_at",
    ]
    fields = readonly_fields

    def has_add_permission(self, request):
        return False  # assets come from `manage.py generate_audio`

    @admin.display(description="IPA", ordering="word__ipa")
    def word_ipa(self, obj):
        return obj.word.ipa

    @admin.display(description="Respelling")
    def word_respelling(self, obj):
        return obj.word.respelling

    @admin.display(description="Listen")
    def player(self, obj):
        return audio_player(obj)

    @admin.action(description="Approve selected audio (replaces the approved one per variant)")
    def approve(self, request, queryset):
        playable = queryset.exclude(
            status__in=[AudioAsset.Status.PENDING, AudioAsset.Status.FAILED]
        ).order_by("created_at")
        approved, seen = 0, set()
        with transaction.atomic():
            for asset in playable:
                slot = (asset.word_id, asset.variant)
                if slot in seen:
                    continue  # one per word and variant: keep the oldest selected
                seen.add(slot)
                AudioAsset.objects.filter(
                    word_id=asset.word_id, variant=asset.variant, status=AudioAsset.Status.APPROVED
                ).exclude(pk=asset.pk).update(status=AudioAsset.Status.READY)
                asset.status = AudioAsset.Status.APPROVED
                asset.save(update_fields=["status", "updated_at"])
                approved += 1
        skipped = queryset.count() - approved
        self.message_user(request, f"Approved {approved} recording(s).", messages.SUCCESS)
        if skipped:
            self.message_user(
                request,
                f"Skipped {skipped}: pending or failed (no file), or a second pick for the same "
                "word and variant.",
                messages.WARNING,
            )

    @admin.action(description="Reject selected audio")
    def reject(self, request, queryset):
        count = queryset.exclude(
            status__in=[AudioAsset.Status.PENDING, AudioAsset.Status.FAILED]
        ).update(status=AudioAsset.Status.REJECTED, updated_at=timezone.now())
        self.message_user(
            request,
            f"Rejected {count} recording(s). To fix a word, edit its TTS text and regenerate.",
            messages.SUCCESS,
        )
