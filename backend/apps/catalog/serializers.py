from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Category, Word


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
        # Step 6 fills these with presigned S3 URLs for approved assets only.
        return {"normal": None, "slow": None}


class WordFilterSerializer(serializers.Serializer):
    """Query parameters accepted by GET /words/."""

    category = serializers.SlugField(required=False, help_text="Category slug.")
    difficulty = serializers.ChoiceField(choices=Word.Difficulty.choices, required=False)
    search = serializers.CharField(
        required=False,
        max_length=100,
        help_text="Case-insensitive match on text, respelling and definition.",
    )
