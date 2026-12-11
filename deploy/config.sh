# Shared names for the deploy scripts. Source this file; do not run it.
# No secret values live here.

PROJECT="lab-speak"
REGION="us-east4"                  # near Neon's AWS us-east-2

REPO="labspeak"                    # Artifact Registry (docker)
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/api"
SERVICE="labspeak-api"             # Cloud Run service
JOB="labspeak-migrate"             # Cloud Run Job that runs migrations

RUN_SA_NAME="labspeak-run"
RUN_SA="${RUN_SA_NAME}@${PROJECT}.iam.gserviceaccount.com"

# Secret Manager secret name -> environment variable it becomes in the container.
SECRET_DJANGO_KEY="django-secret-key"
SECRET_DB_URL="database-url"
SECRET_DB_URL_DIRECT="database-url-direct"
ALL_SECRETS=("$SECRET_DJANGO_KEY" "$SECRET_DB_URL" "$SECRET_DB_URL_DIRECT")

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

gc() { gcloud --project="$PROJECT" --quiet "$@"; }

project_number() { gcloud projects describe "$PROJECT" --format="value(projectNumber)"; }

# Read one variable from .env without printing it. Strips CR and surrounding quotes.
env_value() {
  local name="$1" line value
  line="$(grep -E "^${name}=" "$REPO_ROOT/.env" | tail -n 1 || true)"
  value="${line#*=}"
  value="${value%$'\r'}"
  value="${value#\"}"; value="${value%\"}"
  value="${value#\'}"; value="${value%\'}"
  printf '%s' "$value"
}
