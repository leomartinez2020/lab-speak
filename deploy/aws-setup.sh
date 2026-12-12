#!/usr/bin/env bash
# Idempotent S3 setup: private bucket + least-privilege IAM user (no access key).
# Run: bash deploy/aws-setup.sh   (uses your AWS CLI admin credentials)
set -euo pipefail
source "$(dirname "$0")/config.sh"

caller="$(aws sts get-caller-identity --query Account --output text)"
[[ "$caller" == "$AWS_ACCOUNT" ]] || { echo "AWS CLI is on account $caller, expected $AWS_ACCOUNT" >&2; exit 1; }

echo "== Bucket s3://$S3_BUCKET ($S3_REGION)"
if ! aws s3api head-bucket --bucket "$S3_BUCKET" 2>/dev/null; then
  aws s3api create-bucket --bucket "$S3_BUCKET" --region "$S3_REGION" >/dev/null
fi
aws s3api put-public-access-block --bucket "$S3_BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-ownership-controls --bucket "$S3_BUCKET" \
  --ownership-controls 'Rules=[{ObjectOwnership=BucketOwnerEnforced}]'
aws s3api put-bucket-encryption --bucket "$S3_BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

echo "== Policy $AWS_POLICY_NAME (GetObject/PutObject on audio/* only)"
policy='{"Version":"2012-10-17","Statement":[{"Sid":"AudioReadWrite","Effect":"Allow",
"Action":["s3:GetObject","s3:PutObject"],"Resource":"arn:aws:s3:::'"$S3_BUCKET"'/audio/*"}]}'
if ! aws iam get-policy --policy-arn "$AWS_POLICY_ARN" >/dev/null 2>&1; then
  aws iam create-policy --policy-name "$AWS_POLICY_NAME" --policy-document "$policy" \
    --description "LabSpeak app: read/write audio objects only" >/dev/null
fi

echo "== IAM user $AWS_APP_USER"
if ! aws iam get-user --user-name "$AWS_APP_USER" >/dev/null 2>&1; then
  aws iam create-user --user-name "$AWS_APP_USER" >/dev/null
fi
aws iam attach-user-policy --user-name "$AWS_APP_USER" --policy-arn "$AWS_POLICY_ARN"

echo "S3 setup done. Next: bash deploy/aws-keys.sh (writes the key to .env and Secret Manager)."
