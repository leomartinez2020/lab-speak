from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Word(models.Model):
    class Difficulty(models.IntegerChoices):
        EASY = 1, "Easy"
        MEDIUM = 2, "Medium"
        HARD = 3, "Hard"

    text = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="words")
    ipa = models.CharField("IPA", max_length=200)
    respelling = models.CharField(max_length=200, help_text="For example: EN-zime")
    definition = models.TextField()
    example_sentence = models.TextField()
    difficulty = models.PositiveSmallIntegerField(choices=Difficulty.choices)
    tts_text = models.CharField(
        "TTS text",
        max_length=200,
        blank=True,
        help_text="Optional override sent to TTS instead of the word text.",
    )
    source_note = models.CharField(
        max_length=300, blank=True, help_text="Where the IPA was checked."
    )
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["text"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(difficulty__gte=1, difficulty__lte=3),
                name="word_difficulty_1_to_3",
            ),
        ]

    def __str__(self) -> str:
        return self.text

    @property
    def transcript(self) -> str:
        """The text sent to TTS: `tts_text` if set, otherwise `text` (spec section 7)."""
        return self.tts_text or self.text


class AudioAsset(models.Model):
    class Variant(models.TextChoices):
        NORMAL = "normal", "Normal"
        SLOW = "slow", "Slow"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        READY = "ready", "Ready"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        FAILED = "failed", "Failed"

    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="audio_assets")
    variant = models.CharField(max_length=10, choices=Variant.choices)
    voice = models.CharField(max_length=50)
    model = models.CharField(max_length=100)
    s3_key = models.CharField(max_length=300, blank=True)
    content_hash = models.CharField(max_length=64, help_text="SHA-256 hex digest.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["word", "variant", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["word", "variant", "content_hash"],
                name="audioasset_unique_word_variant_hash",
            ),
            # The API serves one approved recording per word and variant.
            models.UniqueConstraint(
                fields=["word", "variant"],
                condition=models.Q(status="approved"),
                name="audioasset_one_approved_per_variant",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.word} ({self.variant}, {self.status})"
