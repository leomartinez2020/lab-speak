from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.seeding import DEFAULT_SEED_FILE, SeedError, apply_seed, load_seed


class Command(BaseCommand):
    help = (
        "Load categories and words from the versioned seed file. Existing words are "
        "kept as they are unless --update is given; is_published and source_note are "
        "never changed. New words are created unpublished."
    )

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=DEFAULT_SEED_FILE)
        parser.add_argument(
            "--update",
            action="store_true",
            help="overwrite content fields of existing words from the file",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="report what would change, write nothing"
        )

    def handle(self, *args, file: Path, update: bool, dry_run: bool, **options):
        try:
            data = load_seed(file)
        except SeedError as error:
            raise CommandError(str(error)) from error

        result = apply_seed(data, update=update, dry_run=dry_run)
        prefix = "[dry run] would write: " if dry_run else ""
        self.stdout.write(self.style.SUCCESS(f"{prefix}{result.summary()}"))
