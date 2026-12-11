#!/usr/bin/env bash
# Store production secrets in Secret Manager. Run by a HUMAN, once (and on rotation):
#   bash deploy/set-secrets.sh                 # DB URLs from .env; key generated if missing
#   bash deploy/set-secrets.sh --rotate-key    # also generate a new Django secret key
# Values go straight from .env / the generator into gcloud and are never printed.
set -euo pipefail
source "$(dirname "$0")/config.sh"

ROTATE_KEY=false
[[ "${1:-}" == "--rotate-key" ]] && ROTATE_KEY=true

pooled="$(env_value PRODUCTION_DATABASE_URL)"
direct="$(env_value PRODUCTION_DATABASE_URL_DIRECT)"
[[ -n "$pooled" ]] || { echo "PRODUCTION_DATABASE_URL is missing in .env" >&2; exit 1; }
[[ -n "$direct" ]] || { echo "PRODUCTION_DATABASE_URL_DIRECT is missing in .env" >&2; exit 1; }
[[ "$pooled" == *-pooler.* ]] || { echo "PRODUCTION_DATABASE_URL should be the pooled (-pooler) URL" >&2; exit 1; }
[[ "$direct" != *-pooler.* ]] || { echo "PRODUCTION_DATABASE_URL_DIRECT must not be the pooled URL" >&2; exit 1; }

ensure_secret() {
  if ! gc secrets describe "$1" >/dev/null 2>&1; then
    gc secrets create "$1" --replication-policy=automatic --format=none
  fi
}

has_version() {
  [[ -n "$(gc secrets versions list "$1" --filter="state=ENABLED" --limit=1 --format="value(name)")" ]]
}

add_version() {  # name, value (from stdin-safe printf; never echoed)
  printf '%s' "$2" | gc secrets versions add "$1" --data-file=- --format="value(name)" \
    | sed "s#.*/#  $1: version #"
}

for secret in "${ALL_SECRETS[@]}"; do ensure_secret "$secret"; done

echo "== Database URLs"
add_version "$SECRET_DB_URL" "$pooled"
add_version "$SECRET_DB_URL_DIRECT" "$direct"

echo "== Django secret key"
if $ROTATE_KEY || ! has_version "$SECRET_DJANGO_KEY"; then
  key="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"
  add_version "$SECRET_DJANGO_KEY" "$key"
  unset key
else
  echo "  $SECRET_DJANGO_KEY: kept existing (use --rotate-key to replace)"
fi
unset pooled direct

echo "== Access for $RUN_SA"
for secret in "${ALL_SECRETS[@]}"; do
  gc secrets add-iam-policy-binding "$secret" --member="serviceAccount:$RUN_SA" \
    --role="roles/secretmanager.secretAccessor" --format=none
done

echo "Secrets stored. Running containers pick them up on the next deploy."
