#!/usr/bin/env bash
# One-time (idempotent) project setup: APIs, image repository, service accounts.
# Creates no secrets. Run: bash deploy/setup.sh
set -euo pipefail
source "$(dirname "$0")/config.sh"

echo "== Enabling APIs"
gc services enable run.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com secretmanager.googleapis.com iam.googleapis.com

echo "== Artifact Registry repository: $REPO"
if ! gc artifacts repositories describe "$REPO" --location="$REGION" >/dev/null 2>&1; then
  gc artifacts repositories create "$REPO" --repository-format=docker \
    --location="$REGION" --description="LabSpeak container images"
fi

echo "== Runtime service account: $RUN_SA (no project roles)"
if ! gc iam service-accounts describe "$RUN_SA" >/dev/null 2>&1; then
  gc iam service-accounts create "$RUN_SA_NAME" --display-name="LabSpeak Cloud Run runtime"
fi

# Cloud Build runs as the Compute Engine default service account in new projects.
BUILD_SA="$(project_number)-compute@developer.gserviceaccount.com"
echo "== Build service account: $BUILD_SA"
gc artifacts repositories add-iam-policy-binding "$REPO" --location="$REGION" \
  --member="serviceAccount:$BUILD_SA" --role="roles/artifactregistry.writer" --format=none
for role in roles/logging.logWriter roles/storage.objectViewer; do
  gc projects add-iam-policy-binding "$PROJECT" \
    --member="serviceAccount:$BUILD_SA" --role="$role" --condition=None --format=none
done

echo "Setup done. Next: the human runs 'bash deploy/set-secrets.sh'."
