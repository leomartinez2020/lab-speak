from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.catalog.audio import generate_for_word
from apps.catalog.models import Word


class Command(BaseCommand):
    help = (
        "Generate normal and slow reference audio with TTS, upload it, and mark it ready "
        "for review in admin. Existing assets with the same content hash are skipped."
    )

    def add_arguments(self, parser):
        parser.add_argument("--word", help="only this word slug")
        parser.add_argument("--category", help="only words in this category slug")
        parser.add_argument("--force", action="store_true", help="regenerate existing assets")
        parser.add_argument(
            "--dry-run", action="store_true", help="print what would be generated, call nothing"
        )

    def handle(self, *args, word=None, category=None, force=False, dry_run=False, **options):
        words = Word.objects.select_related("category").order_by("slug")
        if word:
            words = words.filter(slug=word)
        if category:
            words = words.filter(category__slug=category)
        if not words.exists():
            raise CommandError("No words match.")

        model, voice = settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_VOICE
        tts = storage = None
        if not dry_run:
            from services.storage import get_storage
            from services.tts import get_tts

            tts, storage = get_tts(), get_storage()
        self.stdout.write(
            f"model={model} voice={voice} tts={settings.TTS_PROVIDER} "
            f"storage={settings.AUDIO_STORAGE}{' (dry run)' if dry_run else ''}"
        )

        counts = {"generated": 0, "skipped": 0, "failed": 0, "would-generate": 0}
        for item in words:
            for outcome in generate_for_word(
                item, tts, storage, model=model, voice=voice, force=force, dry_run=dry_run
            ):
                counts[outcome.action] += 1
                line = f"{outcome.action:<14} {outcome.key}  {outcome.detail}"
                if outcome.action == "failed":
                    self.stderr.write(self.style.ERROR(line))
                else:
                    self.stdout.write(line)

        summary = ", ".join(f"{n} {action}" for action, n in counts.items() if n)
        if counts["failed"]:
            raise CommandError(f"Some audio failed: {summary}")
        self.stdout.write(self.style.SUCCESS(summary or "nothing to do"))
