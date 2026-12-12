#!/usr/bin/env bash
# Create an access key for the app user and store it WITHOUT printing it:
#   - .env (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION, S3_BUCKET), lines replaced
#   - Secret Manager (aws-access-key-id, aws-secret-access-key), readable by labspeak-run
# Run: bash deploy/aws-keys.sh
set -euo pipefail
source "$(dirname "$0")/config.sh"

count="$(aws iam list-access-keys --user-name "$AWS_APP_USER" --query 'length(AccessKeyMetadata)' --output text)"
if (( count >= 2 )); then
  echo "$AWS_APP_USER already has $count access keys; delete an old one first." >&2
  exit 1
fi

read -r KEY_ID KEY_SECRET < <(aws iam create-access-key --user-name "$AWS_APP_USER" \
  --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text | tr -d '\r')
# (aws.exe on Windows ends lines with CRLF; a stray \r breaks every S3 signature.)
[[ -n "$KEY_ID" && -n "$KEY_SECRET" ]] || { echo "could not create an access key" >&2; exit 1; }
echo "== Created access key ...${KEY_ID: -4} for $AWS_APP_USER"

echo "== Writing .env (values not shown)"
KEY_ID="$KEY_ID" KEY_SECRET="$KEY_SECRET" S3_REGION="$S3_REGION" S3_BUCKET="$S3_BUCKET" \
ENV_FILE="$REPO_ROOT/.env" python - <<'PY'
import os, re
from pathlib import Path

path = Path(os.environ["ENV_FILE"])
lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
values = {
    "AWS_ACCESS_KEY_ID": os.environ["KEY_ID"],
    "AWS_SECRET_ACCESS_KEY": os.environ["KEY_SECRET"],
    "AWS_REGION": os.environ["S3_REGION"],
    "S3_BUCKET": os.environ["S3_BUCKET"],
}
for name, value in values.items():
    pattern = re.compile(rf"^{name}=")
    replaced = False
    for i, line in enumerate(lines):
        if pattern.match(line):
            lines[i] = f"{name}={value}"
            replaced = True
    if not replaced:
        lines.append(f"{name}={value}")
    print(f"  {name}: written")
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY

echo "== Secret Manager"
store() {  # name, value
  if ! gc secrets describe "$1" >/dev/null 2>&1; then
    gc secrets create "$1" --replication-policy=automatic --format=none
  fi
  printf '%s' "$2" | gc secrets versions add "$1" --data-file=- --format="value(name)" \
    | sed "s#.*/#  $1: version #"
  gc secrets add-iam-policy-binding "$1" --member="serviceAccount:$RUN_SA" \
    --role="roles/secretmanager.secretAccessor" --format=none
}
store "$SECRET_AWS_KEY_ID" "$KEY_ID"
store "$SECRET_AWS_SECRET" "$KEY_SECRET"
unset KEY_ID KEY_SECRET

echo "Done. The deployed service picks the key up on the next deploy."
