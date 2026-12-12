#!/usr/bin/env bash
# Smoke-test a deployed URL. Usage: bash deploy/smoke.sh https://<url>
# Set SMOKE_SPA=1 when the URL is Firebase Hosting, to also check the Vue app.
set -euo pipefail
BASE="${1:?usage: smoke.sh https://<service-url>}"
BASE="${BASE%/}"
failures=0

fetch() {  # path -> saves body to a temp file, prints the HTTP code
  curl -sS --retry 3 --retry-all-errors --max-time 30 -w '%{http_code}' -o /tmp/smoke.$$ "$BASE$1" || true
}

check() {  # name, path, expected substring (optional)
  local code body
  code="$(fetch "$2")"
  body="$(cat /tmp/smoke.$$ 2>/dev/null || true)"
  if [[ "$code" == 200 && ( -z "${3:-}" || "$body" == *"$3"* ) ]]; then
    echo "ok    $1 ($2)"
  else
    echo "FAIL  $1 ($2): HTTP $code" >&2
    failures=$((failures + 1))
  fi
  LAST_BODY="$body"
}

if [[ "${SMOKE_SPA:-}" == 1 ]]; then
  check "spa index"   /                    'id="app"'
  check "spa route"   /words/enzyme        'id="app"'
fi
check "health"      /api/v1/health/      '"status":"ok"'
check "categories"  /api/v1/categories/  '['
check "swagger ui"  /api/v1/docs/
check "admin login" /admin/login/        'csrfmiddlewaretoken'

css="$(grep -oE '/static/admin/css/base\.[0-9a-f]+\.css' <<<"$LAST_BODY" | head -n 1 || true)"
if [[ -n "$css" ]]; then
  check "static (WhiteNoise)" "$css"
else
  echo "FAIL  static: no hashed admin CSS link on the login page" >&2
  failures=$((failures + 1))
fi

rm -f /tmp/smoke.$$
if (( failures )); then echo "$failures check(s) failed" >&2; exit 1; fi
echo "All smoke checks passed for $BASE"
