# LabSpeak — progress

This file records where the build stands, so a later session can pick up from here. The plan itself is `spec.md` §12; this file only tracks status. Update it at the end of every step.

**Status (2026-12-12): paused after step 7.** The human is testing the app for several days. **Do not start step 8 until they say so.**

Live:
- App: https://lab-speak.web.app
- Admin: https://lab-speak.web.app/admin/
- API (Cloud Run): https://labspeak-api-309674207771.us-east4.run.app

## Completed steps

| # | Step | Commit | Verified |
|---|---|---|---|
| 1 | Django project, custom user, models, migrations, `CLAUDE.md` | b0200f0 | 25 tests. Neon dev branch instead of Docker Compose Postgres, because Docker isn't installed (human's choice). |
| 2 | Django admin, `seed_words` (30 US-English words, 6 categories) | 0b63d95 | 58 tests; seeding twice creates nothing the second time |
| 3 | Catalog API, OpenAPI schema, CI | 26ce603 | 89 tests; Swagger checked by the human |
| 4 | Early deploy: Cloud Run (us-east4) and Neon production branch | e194e5a | Smoke checks on the public URL; admin and Swagger checked by the human |
| 5 | Gemini TTS trial script | 27545d9 | 20 valid WAVs; the human chose `gemini-3.8-flash-tts` with voice `Iapetus` |
| 6 | S3 storage, `generate_audio`, audio approval in admin | 9b9ac5d | 150 tests; real audio generated on dev, approved and played |
| 7 | Vue app (word list, detail, playback), Firebase Hosting | ad51060 | 155 backend tests, 37 Vitest, 8 Playwright, live smoke check; the human tested on phone and desktop |

Step 7 also fixed three things found while generating production audio:
- Gemini calls now time out after 90 s, and timeouts are retried. A call that never answered had hung `generate_audio`.
- `aws-keys.sh` stored the AWS secret with a trailing `\r`, which broke every presigned URL. The script now strips it, and production refuses AWS keys with whitespace.
- Production uses the `__session` cookie, because Firebase Hosting strips all other cookies.

## Pending steps (spec §12)

| # | Build | Automated check | Human check |
|---|---|---|---|
| 8 | Recording and comparison (`useRecorder` composable, `r` key, microphone permission flow) | Playwright with a fake microphone | Test in Chrome and Safari; deny the permission |
| 9 | Accounts, attempts, review API | Review rules and user isolation | Rate words in Swagger and check due dates |
| 10 | Login, review and progress screens; README | Full E2E suite | Complete the core loop on the public URL |

Each step starts in plan mode and waits for the human's approval, and is committed only after the human's check (see `CLAUDE.md`).

## Open items (not tied to a step)

- **Production content:** only 2 of the 30 words are published (algorithm, cytoplasm). All 60 recordings exist in production with status ready. The rest need approval, a source note and publishing in admin.
- **"Slow" style is weak:** for some words, the slow recording is about as long as the normal one. Examples: cytoplasm (1.42 s against 1.28 s), and on dev, enzyme, asymptote, cache, chromosome, meiosis, photon, quantum and theorem. One option is a stronger slow style in `apps/catalog/audio.py` `STYLES`. Changing it changes the content hash, so every slow recording would be regenerated and approved again.
- **README:** a short root `README.md` (project overview for recruiters) exists. Step 10 still adds the full setup and usage README. `frontend/README.md` is still the scaffold's text.
- **Not pushed:** the repo has no git remote yet, so the commits are local only and CI has never run on GitHub.
- **After the MVP:** spec §13.

## Useful commands

- Deploy the API: `bash deploy/deploy.sh`
- Deploy the frontend: `bash deploy/deploy-frontend.sh`
- Production database commands, run by the human: `bash deploy/with-prod-db.sh seed_words|generate_audio|createsuperuser`
- Live smoke test: `E2E_BASE_URL=https://lab-speak.web.app npx playwright test live`, run from `frontend/`
