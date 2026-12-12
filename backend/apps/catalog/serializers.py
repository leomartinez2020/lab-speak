from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from services.storage import get_storage

from .models import AudioAsset, Category, Word


class CategorySerializer(serializers.ModelSerializer):
    word_count = serializers.IntegerField(read_only=True, help_text="Published words only.")

    class Meta:
        model = Category
        fields = ["name", "slug", "word_count"]


class CategoryRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["slug", "name"]


class WordListSerializer(serializers.ModelSerializer):
    category = CategoryRefSerializer(read_only=True)

    class Meta:
        model = Word
        fields = ["slug", "text", "ipa", "respelling", "difficulty", "category"]


class AudioUrlsSerializer(serializers.Serializer):
    """Presigned URLs for approved audio, or null while none is approved."""

    normal = serializers.URLField(allow_null=True)
    slow = serializers.URLField(allow_null=True)


class WordDetailSerializer(WordListSerializer):
    audio = serializers.SerializerMethodField()

    class Meta(WordListSerializer.Meta):
        fields = [*WordListSerializer.Meta.fields, "definition", "example_sentence", "audio"]

    @extend_schema_field(AudioUrlsSerializer)
    def get_audio(self, word: Word) -> dict:
        """Presigned URLs (15 minutes) for approved audio only; null otherwise."""
        urls = dict.fromkeys(AudioAsset.Variant.values)
        approved = getattr(word, "approved_audio", None)
        if approved is None:
            approved = word.audio_assets.filter(status=AudioAsset.Status.APPROVED)
        if approved:
            storage = self.context.get("storage") or get_storage()
            for asset in approved:
                urls[asset.variant] = storage.url(asset.s3_key)
        return urls


class WordFilterSerializer(serializers.Serializer):
    """Query parameters accepted by GET /words/."""

    category = serializers.SlugField(required=False, help_text="Category slug.")
    difficulty = serializers.ChoiceField(choices=Word.Difficulty.choices, required=False)
    search = serializers.CharField(
        required=False,
        max_length=100,
        help_text="Case-insensitive match on text, respelling and definition.",
    )
