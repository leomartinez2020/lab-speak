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

# --- AWS S3 audio storage (spec section 9) ---
AWS_ACCOUNT="663002155908"
S3_REGION="us-east-1"
S3_BUCKET="labspeak-audio-${AWS_ACCOUNT}"
AWS_APP_USER="labspeak-app"
AWS_POLICY_NAME="labspeak-audio-rw"
AWS_POLICY_ARN="arn:aws:iam::${AWS_ACCOUNT}:policy/${AWS_POLICY_NAME}"
SECRET_AWS_KEY_ID="aws-access-key-id"
SECRET_AWS_SECRET="aws-secret-access-key"

# --- Firebase Hosting (spec section 3) ---
FIREBASE_SITE="lab-speak"
FIREBASE_HOSTS="${FIREBASE_SITE}.web.app,${FIREBASE_SITE}.firebaseapp.com"
