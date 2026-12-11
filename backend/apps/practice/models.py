from django.conf import settings
from django.db import models

from apps.catalog.models import Word


class Rating(models.TextChoices):
    AGAIN = "again", "Again"
    HARD = "hard", "Hard"
    GOOD = "good", "Good"


class Attempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts"
    )
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="attempts")
    rating = models.CharField(max_length=5, choices=Rating.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "created_at"], name="attempt_user_created")]

    def __str__(self) -> str:
        return f"{self.user} · {self.word} · {self.rating}"


class ReviewState(models.Model):
    """Leitner box for one user and word. The review rules arrive in step 9."""

    MIN_BOX = 1
    MAX_BOX = 5

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_states"
    )
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="review_states")
    box = models.PositiveSmallIntegerField(default=MIN_BOX)
    due_at = models.DateTimeField()

    class Meta:
        ordering = ["due_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "word"], name="reviewstate_unique_user_word"),
            models.CheckConstraint(
                condition=models.Q(box__gte=1, box__lte=5), name="reviewstate_box_1_to_5"
            ),
        ]
        indexes = [models.Index(fields=["user", "due_at"], name="reviewstate_user_due")]

    def __str__(self) -> str:
        return f"{self.user} · {self.word} · box {self.box}"
