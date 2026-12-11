# Pronunciation Trainer — Specification

## How to work with this spec (instructions for Claude Code)

- Build one step at a time (section 12). Stop after each one and show how you verified it.
- Start each step in plan mode. Wait for approval before writing code.
- Write tests with the feature, not afterwards.
- Before using the Gemini SDK, check the current official docs. Do not write calls from memory.
- Never commit secrets. Keep `.env.example` up to date.
- If something here is ambiguous or turns out to be wrong, ask. Do not guess.
- In step 1, create a short `CLAUDE.md` with the commands and conventions of this repo.

## 1. Goal

A web app that helps non-native English speakers pronounce scientific and technical words (for example: *enzyme, stoichiometry, mitochondria, cache, schema*).

**Core loop:** pick a word → read its IPA and meaning → listen (normal or slow) → record yourself → compare → rate yourself → review again later.

## 2. Scope

**In the MVP**
- Curated word catalog by category (chemistry, biology, computing, math, physics)
- Pre-generated reference audio, normal and slow
- Record and replay your own voice in the browser
- Self-rating (`again`, `hard`, `good`) and a simple review queue
- Accounts for saving progress; browsing and listening work without one
- Content management and audio review in Django admin

**Not in the MVP**
- Automatic pronunciation scoring
- Uploading or storing user recordings
- Users submitting their own words (this keeps TTS cost and abuse under control)
- Native mobile apps, payments, social features

## 3. Architecture

| Layer | Choice |
|---|---|
| Frontend | Vue 3 (`<script setup>`), TypeScript strict, Vite, Pinia, Vue Router |
| Frontend hosting | Firebase Hosting, rewriting `/api/**` and `/admin/**` to Cloud Run |
| Backend | Python 3.12+, Django 5.2 LTS, Django REST Framework, gunicorn |
| Runtime | Google Cloud Run (container) |
| Database | Neon (PostgreSQL), psycopg 3 |
| Audio storage | AWS S3, private bucket |
| TTS | Gemini API through the `google-genai` SDK |
| CI | GitHub Actions |

```
Browser ── Firebase Hosting (Vue SPA)
             └─ /api ── Cloud Run (DRF) ── Neon
                                        └─ presigned URL ── S3
Admin command / Cloud Run Job ── Gemini TTS ── S3 + Neon
```

Audio is generated ahead of time. **No public request ever calls Gemini.**

## 4. Repository layout

```
backend/
  config/            settings (base, dev, prod), urls
  apps/catalog/      categories, words, audio
  apps/practice/     attempts, review schedule
  apps/accounts/     registration, auth
  services/tts.py    Gemini client behind an interface
  services/storage.py  S3 client behind an interface
  Dockerfile
frontend/
  src/{api,components,composables,stores,views,types}
e2e/                 Playwright
.github/workflows/
```

## 5. Data model

- **User**: custom model extending `AbstractUser`, set as `AUTH_USER_MODEL` before the first migration
- **Category**: `name`, `slug`
- **Word**: `text`, `slug` (unique), `category`, `ipa`, `respelling` (e.g. `EN-zime`), `definition`, `example_sentence`, `difficulty` (1–3), `tts_text` (optional override), `source_note` (where the IPA was checked), `is_published`
- **AudioAsset**: `word`, `variant` (`normal`, `slow`), `voice`, `model`, `s3_key`, `content_hash`, `status` (`pending`, `ready`, `approved`, `rejected`, `failed`), `error`, timestamps. Unique on `(word, variant, content_hash)`
- **Attempt**: `user`, `word`, `rating`, `created_at`
- **ReviewState**: `user`, `word`, `box` (1–5), `due_at`. Unique on `(user, word)`

**Review rule (Leitner):** `again` → box 1; `hard` → same box; `good` → next box (max 5). Days until due by box: 0, 1, 3, 7, 14.

## 6. API (`/api/v1`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/categories/` | no | List categories |
| GET | `/words/?category=&difficulty=&search=` | no | Paginated published words |
| GET | `/words/{slug}/` | no | Detail with presigned audio URLs |
| POST | `/auth/register/`, `/auth/token/`, `/auth/token/refresh/` | no | JWT (simplejwt) |
| POST | `/attempts/` | yes | Save a rating and update the schedule |
| GET | `/review/due/` | yes | Words due now |
| GET | `/progress/` | yes | Counts by box and category |
| GET | `/health/` | no | Liveness, no database query |

- Only `approved` audio is returned.
- Presigned URLs expire after 15 minutes.
- Throttle anonymous requests and auth endpoints.
- Publish an OpenAPI schema (drf-spectacular) and generate the frontend types from it.

## 7. Audio generation

**Command:** `python manage.py generate_audio [--word SLUG] [--category SLUG] [--force] [--dry-run]`

- Model from `GEMINI_TTS_MODEL`, default `gemini-3.8-flash-tts`. Voice from `GEMINI_TTS_VOICE`, default `Iapetus`.
- The transcript is `tts_text` if set, otherwise `text`. Send only the words to be spoken.
- Tone and speed go in the style annotation, not in the transcript.
- Non-streaming output is WAV (24 kHz, mono, 16-bit). Store it as is.
- `content_hash` = SHA-256 of transcript, style, voice and model. Skip if that asset already exists.
- S3 key: `audio/{word_slug}/{variant}-{content_hash}.wav`
- Retry with exponential backoff on 429 and 5xx. One failed word must not stop the batch.
- `--dry-run` prints what would be generated and calls nothing.

**Human approval is required.** The Gemini TTS guide does not document IPA or phoneme input, so correct pronunciation is not guaranteed. In admin, a reviewer plays each file next to the IPA, then approves or rejects it. To fix a bad one, edit `tts_text` and regenerate.

### 7.1 TTS trial (step 5)

A standalone script, `backend/scripts/tts_trial.py`, run from the terminal. No web console, Django, database or S3. If the file already exists, review and reuse it.

- Words: stoichiometry, cache, enzyme, mitochondria, schema, chromatography, isomer, algorithm, phenolphthalein, hypothesis
- Writes normal and slow WAV files (20 in total) to `tts_trial_output/{model}_{voice}/`, which is gitignored
- Options: `--model`, `--voice`, `--out`, `--force`, `--dry-run`
- Loads `.env`; skips existing files; one failure does not stop the batch; exits non-zero if any failed
- Checks that each file is a readable, non-empty WAV

```bash
pip install "google-genai>=2.25.0" python-dotenv
python backend/scripts/tts_trial.py --dry-run
python backend/scripts/tts_trial.py
```

**Creating the API key from the terminal** (the human runs this once):

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud services enable generativelanguage.googleapis.com apikeys.googleapis.com
gcloud iam service-accounts create tts-trial
gcloud beta services api-keys create \
  --display-name="tts-trial" \
  --service-account="tts-trial@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --api-target=service=generativelanguage.googleapis.com
KEY_NAME=$(gcloud services api-keys list \
  --filter="displayName=tts-trial" --format="value(name)")
gcloud services api-keys get-key-string "$KEY_NAME" --format="value(keyString)"
```

Paste the printed key into `.env` as `GEMINI_API_KEY`.

**Human check:** listen to every file and record pass or fail per word, checking doubtful ones against a dictionary. For failures, try a respelling as the input text; a working one becomes the word's `tts_text`.

## 8. Frontend

| Route | View |
|---|---|
| `/` | Categories and a "review now" count |
| `/words` | List with filters and search |
| `/words/:slug` | Practice screen |
| `/review` | Queue of due words |
| `/progress` | Summary |
| `/login`, `/register` | Auth |

**Practice screen:** word, IPA, respelling, definition, example, play normal, play slow, record, play my recording, rating buttons.

- `useRecorder` composable using `MediaRecorder`; pick the format with `isTypeSupported` (Safari differs from Chrome)
- Handle: permission denied, no microphone, unsupported browser. Listening must still work.
- Recordings stay in memory and are discarded on leaving the word. Say so in the UI.
- Mobile first, keyboard accessible (space = play, `r` = record), WCAG AA contrast

## 9. Configuration and deployment

### Secrets and `.env`

- Local development reads a `.env` file at the repository root. The human creates it and fills in the values.
- Add `.env` to `.gitignore` and `.dockerignore` in step 1.
- Commit `.env.example` with every variable name and no real values.
- Claude Code must not print, log or commit secret values.
- Production does not use the file: the same variables come from Secret Manager.

**Environment variables:** `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL` (pooled), `DATABASE_URL_DIRECT` (migrations), `GEMINI_API_KEY`, `GEMINI_TTS_MODEL`, `GEMINI_TTS_VOICE`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, `S3_BUCKET`

- Secrets live in Google Secret Manager.
- With Neon's pooled connection: `CONN_MAX_AGE=0` and `DISABLE_SERVER_SIDE_CURSORS=True`.
- Migrations run as a separate Cloud Run Job, never at container start.
- Cloud Run: min instances 0, max instances 2, to cap cost.
- S3: block all public access. IAM user limited to `GetObject` and `PutObject` on `audio/*`. Add CORS only if the frontend fetches audio with JavaScript.
- Later hardening: replace the AWS keys with identity federation from the Cloud Run service account to an IAM role.
- Static files for admin: WhiteNoise.
- Local development: Docker Compose with Postgres, and fake TTS and storage services so no cloud account is needed.

## 10. Testing

| Level | Tool | Must cover |
|---|---|---|
| Backend | pytest, pytest-django | Review rules, permissions, user isolation, hash and skip logic, retries |
| Frontend | Vitest, Vue Test Utils | Recorder states, rating flow, auth store |
| E2E | Playwright (TypeScript, page objects) | Browse → play → record → rate; login; review queue |

- Tests never call real Gemini or S3.
- Use Chromium's fake media device flags to test recording.
- One opt-in smoke test (`-m live`) generates a single real file and checks that it is a valid, non-empty WAV.
- CI runs lint (ruff, eslint), type checks (`vue-tsc`), unit tests and E2E on every pull request.

## 11. Seed data

`seed_words` loads 30 words from a versioned JSON file, with at least 5 per category. Claude Code may draft the entries, but each IPA value stays unpublished until a human checks it against a dictionary.

## 12. Steps

Do one step per session. A step is finished only when its tests pass **and** the human has done the manual check and approved it. Then commit. Do not start the next step or build ahead.

| # | Build | Automated check | Human check |
|---|---|---|---|
| 1 | Django project, Docker Compose with Postgres, custom user model, models, migrations, `CLAUDE.md` | Model and constraint tests; `makemigrations --check` | Read the models and migrations |
| 2 | Django admin, `seed_words` | Seeding twice creates no duplicates | Add and edit a word in admin; check the IPA |
| 3 | Catalog API, OpenAPI schema, CI | API tests: filters, pagination, unpublished words hidden | Try the endpoints in Swagger UI |
| 4 | Early deploy: Cloud Run and Neon | Health check on the public URL | Open admin and the API online |
| 5 | TTS trial script: 10 hard words, local WAV files (section 7.1) | Files are valid, non-empty WAV | Listen to all 10 and decide on model and voice |
| 6 | S3 storage, `generate_audio`, audio approval in admin | Fake-service tests: hashing, skipping, retries | Generate, approve and play real audio |
| 7 | Vue app: word list and detail with playback; Firebase Hosting | Vitest, `vue-tsc`, first Playwright test | Use it on a phone and a desktop |
| 8 | Recording and comparison | Playwright with a fake microphone | Test in Chrome and Safari; deny permission |
| 9 | Accounts, attempts, review API | Review rules and user isolation | Rate words in Swagger and check due dates |
| 10 | Login, review and progress screens; README | Full E2E suite | Complete the core loop on the public URL |

At the end of each step, report what changed, the test output, and the exact commands for the human check.

## 13. After the MVP

- Pronunciation feedback from the user's recording (needs a consent and retention design first)
- Syllable stress highlighting
- Minimal pairs and common errors by first language, starting with Spanish speakers
- US and UK voices
