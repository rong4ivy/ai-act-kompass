#!/usr/bin/env bash
# Deploy AI Act Kompass to Google Cloud Run (free tier). Run from the repository root:
#   deploy/cloudrun.sh
# One-time setup (APIs, the mistral-api-key secret, log exclusion): see docs/deploy.md.
# Google builds the image (Cloud Build, linux/amd64) from the Dockerfile; nothing is built locally.
set -euo pipefail

PROJECT="${PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-europe-west1}"      # Belgium: EU, and supports custom domain mappings
SERVICE="${SERVICE:-aiactkompass}"
HOPS="${KOMPASS_TRUST_PROXY:-1}"      # X-Forwarded-For entries appended by Google (verify)

gcloud run deploy "$SERVICE" --quiet \
  --project "$PROJECT" --region "$REGION" --source . \
  --port 8000 --cpu 1 --memory 2Gi --cpu-boost \
  --min-instances 0 --max-instances 1 --concurrency 20 --timeout 300 \
  --set-secrets MISTRAL_API_KEY=mistral-api-key:latest \
  --set-env-vars "KOMPASS_TRUST_PROXY=$HOPS" \
  --allow-unauthenticated

# Keep only the newest images, so storage stays (close to) free.
gcloud artifacts docker images list "$REGION-docker.pkg.dev/$PROJECT/cloud-run-source-deploy/$SERVICE" \
  --sort-by=~UPDATE_TIME --format='value(version)' 2>/dev/null | tail -n +3 | while read -r digest; do
  gcloud artifacts docker images delete -q --delete-tags \
    "$REGION-docker.pkg.dev/$PROJECT/cloud-run-source-deploy/$SERVICE@$digest" >/dev/null || true
done
gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" \
  --format='value(status.url)'
