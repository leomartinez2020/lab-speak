FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

ENV PATH="/app/.venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings.prod

# Settings parse these at import time. Build-only placeholders, never used at runtime:
# Cloud Run injects the real values from Secret Manager.
RUN DJANGO_SECRET_KEY=build-only-placeholder \
    DATABASE_URL=postgres://build:build@localhost:5432/build \
    AUDIO_STORAGE=s3 S3_BUCKET=build-only AWS_REGION=us-east-1 \
    python manage.py collectstatic --noinput

RUN useradd --system --uid 10001 --no-create-home app && chown -R app /app/staticfiles
USER app

# Migrations are NOT run here; they run as the labspeak-migrate Cloud Run Job.
CMD exec gunicorn config.wsgi:application \
    --bind ":${PORT:-8080}" \
    --workers 2 --threads 4 --timeout 30 \
    --access-logfile - --error-logfile -
