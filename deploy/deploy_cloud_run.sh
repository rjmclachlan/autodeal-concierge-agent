#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID before running deploy_cloud_run.sh}"
REGION="${GCP_REGION:-us-central1}"
SERVICE_NAME="${CLOUD_RUN_SERVICE:-autodeal-concierge-agent}"
API_KEY_SECRET="${GOOGLE_API_KEY_SECRET:-google-api-key}"

echo "Deploying ${SERVICE_NAME} to Cloud Run in ${PROJECT_ID} (${REGION})..."

gcloud run deploy "${SERVICE_NAME}" \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --source . \
  --platform managed \
  --allow-unauthenticated \
  --set-env-vars "GEMINI_MODEL=gemini-2.5-flash,OTEL_ENABLED=true" \
  --set-secrets "GOOGLE_API_KEY=${API_KEY_SECRET}:latest" \
  --memory 1Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3
