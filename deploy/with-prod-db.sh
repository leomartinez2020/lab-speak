#!/usr/bin/env bash
# Run a manage.py command locally against the Neon PRODUCTION branch. Run by a HUMAN,
# in your own terminal (createsuperuser is interactive):
#   bash deploy/with-prod-db.sh seed_words
#   bash deploy/with-prod-db.sh createsuperuser
set -euo pipefail
source "$(dirname "$0")/config.sh"
[[ $# -gt 0 ]] || { echo "usage: with-prod-db.sh <manage.py command> [args]" >&2; exit 2; }

DATABASE_URL="$(env_value PRODUCTION_DATABASE_URL)"
DATABASE_URL_DIRECT="$(env_value PRODUCTION_DATABASE_URL_DIRECT)"
[[ -n "$DATABASE_URL" && -n "$DATABASE_URL_DIRECT" ]] \
  || { echo "PRODUCTION_DATABASE_URL and PRODUCTION_DATABASE_URL_DIRECT must be set in .env" >&2; exit 1; }
export DATABASE_URL DATABASE_URL_DIRECT
export DJANGO_SETTINGS_MODULE="config.settings.dev"

echo ">>> Running 'manage.py $*' against the PRODUCTION database"
cd "$REPO_ROOT/backend"
uv run python manage.py "$@"
