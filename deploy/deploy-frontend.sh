#!/usr/bin/env bash
# Build the Vue app and deploy it to Firebase Hosting, then smoke-test through Hosting.
# Run: bash deploy/deploy-frontend.sh
set -euo pipefail
source "$(dirname "$0")/config.sh"
cd "$REPO_ROOT/frontend"

echo "== Install, check and build"
npm ci --no-fund --no-audit
npm run type-check
npm run build-only

echo "== Deploy to Firebase Hosting ($FIREBASE_SITE)"
cd "$REPO_ROOT"
firebase deploy --only hosting --project "$PROJECT" --non-interactive

echo "== Smoke test"
SMOKE_SPA=1 bash "$(dirname "$0")/smoke.sh" "https://${FIREBASE_SITE}.web.app"
