# LabSpeak

A pronunciation trainer for scientific and technical English. The source of truth is `spec.md`.

## Working rules
- Build one step from `spec.md` section 12 per session. Plan first and wait for approval. Do not build ahead.
- Write tests with each feature. Commit only after the human approves the step.
- Never print, log or commit secrets. Do not read `.env`. When you add a variable, also add it to `.env.example`.
- Check the current Gemini SDK docs before writing calls to it. Tests never call real Gemini or S3.
- If the spec is ambiguous or wrong, ask.

## Backend (`backend/`, Python 3.12, uv, Django 5.2)
Run these from `backend/`:
- Install: `uv sync`
- Tests: `uv run pytest`. They use `config.settings.test` and Neon's **direct** URL `DATABASE_URL_DIRECT`.
- Lint: `uv run ruff check .`, then `uv run ruff format .`
- Migrations check: `uv run python manage.py makemigrations --check --dry-run`
- Migrate: `uv run python manage.py migrate --settings=config.settings.migrate`. This uses the direct URL and never runs at container start.
- Dev server: `uv run python manage.py runserver` with `config.settings.dev`. Admin is at `/admin/`.
- Admin user: `uv run python manage.py createsuperuser`
- Seed words: `uv run python manage.py seed_words [--update] [--dry-run] [--file PATH]`
  - The seed file is `apps/catalog/seed/words_v1.json`. Bump the version if its format changes.
  - Re-running only adds missing words. `--update` overwrites content fields but never `is_published` or `source_note`.

## Settings
- The settings modules are `config/settings/{base,dev,prod,test,migrate}.py`.
- Environment values come from `.env` at the repo root locally and from Secret Manager in production.
- The app uses Neon's pooled `DATABASE_URL`, with `CONN_MAX_AGE=0` and `DISABLE_SERVER_SIDE_CURSORS=True`.

## Conventions
- Apps live in `backend/apps/<name>`, with labels `accounts`, `catalog` and `practice`.
- `AUTH_USER_MODEL = "accounts.User"`
- Data rules (unique, ranges) are database constraints, not only validation. Test them with `IntegrityError`.
- Choice values match the spec exactly, for example ratings `again`, `hard`, `good`.
- IPA and respellings are US English (General American).
- Drafted IPA stays unpublished until a human checks it. Admin will not publish a word that has no `source_note`.
