# LabSpeak

A pronunciation trainer for scientific and technical English. The source of truth is `spec.md`.

## Working rules
- Build one step from `spec.md` section 12 per session. Plan first and wait for approval. Do not build ahead.
- Read `PROGRESS.md` first: it records which steps are done, which are pending, and open items. Update it at the end of each step.
- Write tests with each feature. Commit only after the human approves the step.
- Git: never commit to `main`. Start each change on a new branch (`step-N-<name>`, `fix/<topic>` or `docs/<topic>`), push it and open a pull request. The human merges it. CI must pass on the PR.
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
- API: served under `/api/v1/`. Swagger UI is at `/api/v1/docs/` and the schema at `/api/v1/schema/`.
- OpenAPI schema: after any API change, regenerate it with `uv run python manage.py spectacular --validate --fail-on-warn --file openapi.yaml` and commit it. A test and CI fail if it's stale.
- Seed words: `uv run python manage.py seed_words [--update] [--dry-run] [--file PATH]`
  - The seed file is `apps/catalog/seed/words_v1.json`. Bump the version if its format changes.
  - Re-running only adds missing words. `--update` overwrites content fields but never `is_published` or `source_note`.

## Audio (step 6)
- Generate audio: `uv run python manage.py generate_audio [--word SLUG] [--category SLUG] [--force] [--dry-run]`
  - It skips any asset whose content hash already exists with status ready, approved or rejected, and retries failed or pending ones.
  - It exits non-zero if anything failed.
- Services:
  - `services/tts.py` has `GeminiTTS` and `FakeTTS`, selected by `TTS_PROVIDER` (`gemini` or `fake`).
  - `services/storage.py` has `S3Storage`, `LocalFakeStorage` (writes to `.local_audio/`, served at `/dev-audio/` only when DEBUG is on) and `MemoryStorage`, selected by `AUDIO_STORAGE` (`s3` or `fake`).
  - dev and test default to fake. prod requires s3.
- Review: in admin, Audio assets, or the inline on each word. Play each file next to the IPA, then use Approve or Reject.
  - The database allows only one approved asset per word and variant. Approving a new one moves the old one back to ready.
  - To fix a bad recording, edit the word's `tts_text` and regenerate.
- The API returns presigned URLs (15 minutes) for approved audio only.
- AWS setup:
  - `bash deploy/aws-setup.sh` creates the private bucket `labspeak-audio-663002155908` (us-east-1) and the IAM user `labspeak-app`, which can only Get and Put on `audio/*`.
  - `bash deploy/aws-keys.sh` writes the user's key to `.env` and Secret Manager without printing it.

## TTS trial (step 5, `backend/scripts/tts_trial.py`)
This script runs alone, with no Django. Run these from `backend/`:
- `uv run python scripts/tts_trial.py [--dry-run] [--model M] [--voice V] [--force] [--word SLUG --text RESPELLING]`
- The output goes to `tts_trial_output/{model}_{voice}/`, which is gitignored.
- Gemini TTS uses the Interactions API (`client.interactions.create`) with `api_version` `v1beta`.
  - The transcript holds only the words to speak. Tone and pace go in `speech_metadata.style`.
  - Unary output is WAV, 24 kHz, mono, 16-bit.
- google-genai is pinned `>=2.25.0,<3`, because 3.x changed its defaults.
- Each Gemini call times out after 90 s (`REQUEST_TIMEOUT_MS` in `services/tts.py`; the SDK option is in milliseconds). A timeout raises the SDK's `APITimeoutError` (the httpx error is its `__cause__`) and is retried like 429 and 5xx.
- Interactions errors carry `status_code`, not `code`.
- Live test (real Gemini, opt-in): `uv run pytest -m live`. The default run excludes it.

## Frontend (`frontend/`, Vue 3 + TypeScript strict, Vite, Pinia, Vue Router)
Run these from `frontend/`:
- Dev: `npm run dev`, with Django's `runserver` on :8000. Vite proxies `/api`, `/admin`, `/static` and `/dev-audio` to it.
- Checks: `npm run lint:check` (oxlint + eslint), `npm run type-check` (vue-tsc), `npx vitest run`, `npx playwright test`
  - Playwright runs against the production build, with the API mocked by `e2e/support/mockApi.ts`. Page objects are in `e2e/pages/`.
  - `E2E_BASE_URL=https://lab-speak.web.app npx playwright test live` is an opt-in smoke test of the deployed site.
- API types: `npm run gen:types` regenerates `src/types/api.d.ts` from `backend/openapi.yaml`. Commit the result; CI fails on drift.
  - It uses pinned `openapi-typescript@7.13.0` with TypeScript 5 through `npx`, because it doesn't support the app's TypeScript 6. Prettier ignores the file.
- The API client is `src/api/` (openapi-fetch, same-origin `/api/v1`). Errors become `ApiError` with a status (0 means network error).
- Colour tokens live in `src/styles/tokens.ts`. A test checks every text/background pair against WCAG AA, so change colours there.
- Presigned audio URLs expire after 15 minutes. `useAudioPlayer` refetches the word when its data is older than 12 minutes, and retries once after a failed play.

## Firebase Hosting
- Config: `firebase.json` and `.firebaserc`. The site is `lab-speak`, at https://lab-speak.web.app.
- `/api/**`, `/admin/**` and `/static/**` are rewritten to Cloud Run `labspeak-api` (us-east4). Everything else falls back to `index.html`.
- Hosting strips every cookie except `__session`, so prod uses `SESSION_COOKIE_NAME="__session"` and `CSRF_USE_SESSIONS=True`.
- Deploy the frontend: `bash deploy/deploy-frontend.sh`. It builds, deploys, then runs the smoke check with `SMOKE_SPA=1`.
- `deploy.sh` adds the Firebase domains to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

## Settings
- The settings modules are `config/settings/{base,dev,prod,test,migrate}.py`.
- Environment values come from `.env` at the repo root locally and from Secret Manager in production.
- The app uses Neon's pooled `DATABASE_URL`, with `CONN_MAX_AGE=0` and `DISABLE_SERVER_SIDE_CURSORS=True`.

## Deploy (`deploy/`, bash; GCP project `lab-speak`, region `us-east4`)
- Names live in `deploy/config.sh`.
- One-time setup: `bash deploy/setup.sh`. It enables APIs and creates the image repo and service accounts.
- Secrets: the **human** runs `bash deploy/set-secrets.sh`. It reads `PRODUCTION_DATABASE_URL*` from `.env` into Secret Manager and generates the Django key. Never run it yourself or print secret values.
- Deploy: `bash deploy/deploy.sh`. It builds with Cloud Build, runs the `labspeak-migrate` job, deploys `labspeak-api` and runs the smoke check.
- Smoke check: `bash deploy/smoke.sh https://<service-url>`
- Prod DB commands: the **human** runs `bash deploy/with-prod-db.sh seed_words|createsuperuser` in their own terminal.
- Runtime: gunicorn and WhiteNoise. The service is public, with min 0 and max 2 instances. The runtime service account `labspeak-run` can only read its secrets (Django key, database URLs, AWS key).

## CI
- The workflow is `.github/workflows/ci.yml`.
  - The backend job runs ruff, a format check, `makemigrations --check`, a schema drift check and pytest.
  - The frontend job runs a type-generation drift check, lint, vue-tsc, Vitest and Playwright.
- CI uses a Postgres 17 service container, never Neon, and needs no secrets.
- Line endings are LF (see `.gitattributes`).

## Conventions
- The public API returns only published words, and only approved audio.
- The API uses JSON only. Anonymous requests are throttled; `/health/` is not throttled and makes no database queries.
- Apps live in `backend/apps/<name>`, with labels `accounts`, `catalog` and `practice`.
- `AUTH_USER_MODEL = "accounts.User"`
- Data rules (unique, ranges) are database constraints, not only validation. Test them with `IntegrityError`.
- Choice values match the spec exactly, for example ratings `again`, `hard`, `good`.
- IPA and respellings are US English (General American).
- Drafted IPA stays unpublished until a human checks it. Admin will not publish a word that has no `source_note`.
