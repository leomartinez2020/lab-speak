#!/usr/bin/env bash
# Build the image, run migrations as a Cloud Run Job, deploy the service, smoke-test it.
# Run: bash deploy/deploy.sh
set -euo pipefail
source "$(dirname "$0")/config.sh"
cd "$REPO_ROOT"

TAG="$(git rev-parse --short HEAD)"
[[ -z "$(git status --porcelain)" ]] || TAG="${TAG}-dirty-$(date +%Y%m%d%H%M%S)"
REF="${IMAGE}:${TAG}"

NUMBER="$(project_number)"
HOST="${SERVICE}-${NUMBER}.${REGION}.run.app"

SECRETS="DJANGO_SECRET_KEY=${SECRET_DJANGO_KEY}:latest,DATABASE_URL=${SECRET_DB_URL}:latest"
AWS_SECRETS="AWS_ACCESS_KEY_ID=${SECRET_AWS_KEY_ID}:latest,AWS_SECRET_ACCESS_KEY=${SECRET_AWS_SECRET}:latest"

echo "== Build $REF (Cloud Build)"
gc builds submit backend --tag="$REF"

echo "== Migrations: job $JOB"
gc run jobs deploy "$JOB" --region="$REGION" --image="$REF" \
  --service-account="$RUN_SA" \
  --set-secrets="${SECRETS},DATABASE_URL_DIRECT=${SECRET_DB_URL_DIRECT}:latest" \
  --command=python --args=manage.py,migrate,--settings=config.settings.migrate,--noinput \
  --max-retries=0 --task-timeout=600
gc run jobs execute "$JOB" --region="$REGION" --wait

hosts_env() {  # comma-separated hosts -> env vars, using @ as the list delimiter
  local hosts="$1" origins=""
  IFS=',' read -ra list <<<"$hosts"
  for h in "${list[@]}"; do origins+="${origins:+,}https://$h"; done
  printf '^@^ALLOWED_HOSTS=%s@CSRF_TRUSTED_ORIGINS=%s@AUDIO_STORAGE=s3@AWS_REGION=%s@S3_BUCKET=%s' \
    "$hosts" "$origins" "$S3_REGION" "$S3_BUCKET"
}

echo "== Deploy service $SERVICE"
gc run deploy "$SERVICE" --region="$REGION" --image="$REF" \
  --service-account="$RUN_SA" --allow-unauthenticated \
  --min-instances=0 --max-instances=2 --memory=512Mi --cpu=1 --timeout=60 \
  --set-secrets="${SECRETS},${AWS_SECRETS}" \
  --set-env-vars="$(hosts_env "$HOST,$FIREBASE_HOSTS")"

# Cloud Run may also serve a second (hash-based) URL. Allow every URL it reports,
# plus the Firebase Hosting domains that rewrite /api and /admin to this service.
urls="$(gc run services describe "$SERVICE" --region="$REGION" \
  --format="value(metadata.annotations['run.googleapis.com/urls'])")"
all_hosts="$(python -c 'import json,sys; u=json.loads(sys.argv[1] or "[]"); \
print(",".join(sorted({x.split("://",1)[1].rstrip("/") for x in u})))' "$urls")"
all_hosts="${all_hosts:-$HOST},$FIREBASE_HOSTS"
if [[ "$all_hosts" != "$HOST,$FIREBASE_HOSTS" ]]; then
  echo "== Allowing all service URLs: $all_hosts"
  gc run services update "$SERVICE" --region="$REGION" \
    --update-env-vars="$(hosts_env "$all_hosts")"
fi

echo "== Smoke test"
bash "$(dirname "$0")/smoke.sh" "https://$HOST"
