#!/usr/bin/env bash
set -euo pipefail

: "${AWS_REGION:?set AWS_REGION}"
: "${APPRUNNER_SERVICE_ARN:?set APPRUNNER_SERVICE_ARN}"
: "${AGENTSHIELD_OAUTH_REDIRECT_URI:?set AGENTSHIELD_OAUTH_REDIRECT_URI}"
: "${AGENTSHIELD_CORS_ORIGINS:?set AGENTSHIELD_CORS_ORIGINS}"

SECRET_NAME="${SECRET_NAME:-agentshield/google-oauth-client-secret}"
ENV_FILE="$(cd "$(dirname "$0")" && pwd)/.env"

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

: "${AGENTSHIELD_GOOGLE_CLIENT_ID:?set AGENTSHIELD_GOOGLE_CLIENT_ID or add it to backend/.env}"
: "${AGENTSHIELD_GOOGLE_CLIENT_SECRET:?set AGENTSHIELD_GOOGLE_CLIENT_SECRET or add it to backend/.env}"

if aws secretsmanager describe-secret --secret-id "$SECRET_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
  SECRET_ARN="$(aws secretsmanager describe-secret --secret-id "$SECRET_NAME" --region "$AWS_REGION" --query ARN --output text)"
else
  SECRET_ARN="$(aws secretsmanager create-secret --name "$SECRET_NAME" --region "$AWS_REGION" --query ARN --output text)"
fi

aws secretsmanager put-secret-value \
  --secret-id "$SECRET_ARN" \
  --secret-string "$AGENTSHIELD_GOOGLE_CLIENT_SECRET" \
  --region "$AWS_REGION" >/dev/null

aws apprunner update-service \
  --service-arn "$APPRUNNER_SERVICE_ARN" \
  --region "$AWS_REGION" \
  --environment-variables \
    "Name=AGENTSHIELD_GOOGLE_CLIENT_ID,Value=$AGENTSHIELD_GOOGLE_CLIENT_ID" \
    "Name=AGENTSHIELD_GMAIL_LIVE,Value=true" \
    "Name=AGENTSHIELD_OAUTH_REDIRECT_URI,Value=$AGENTSHIELD_OAUTH_REDIRECT_URI" \
    "Name=AGENTSHIELD_CORS_ORIGINS,Value=$AGENTSHIELD_CORS_ORIGINS" \
  --secrets \
    "Name=AGENTSHIELD_GOOGLE_CLIENT_SECRET,ValueFrom=$SECRET_ARN"
