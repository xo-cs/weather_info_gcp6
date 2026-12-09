#!/usr/bin/env bash
#
# Redeploy the container after code changes. Infrastructure must exist already
# (run scripts/bootstrap_gcp.sh once).
#
# Usage: ./scripts/deploy.sh [PROJECT_ID] [REGION]
#
set -euo pipefail

cd "$(dirname "$0")/.."

PROJECT_ID="${1:-$(gcloud config get-value project 2>/dev/null || true)}"
REGION="${2:-us-central1}"
SERVICE="weather-info"
SA_EMAIL="weather-app@${PROJECT_ID}.iam.gserviceaccount.com"

[[ -n "$PROJECT_ID" && "$PROJECT_ID" != "(unset)" ]] || {
  echo "No project id. Usage: $0 PROJECT_ID [REGION]" >&2
  exit 1
}
[[ -f .env.deploy ]] || {
  echo "Missing .env.deploy. Run scripts/bootstrap_gcp.sh $PROJECT_ID $REGION first." >&2
  exit 1
}

# shellcheck disable=SC1091
source .env.deploy

BUCKET="${EXPORT_BUCKET:-${PROJECT_ID}-weather-exports}"

gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --service-account "$SA_EMAIL" \
  --set-env-vars="GOOGLE_CLOUD_PROJECT=$PROJECT_ID,EXPORT_BUCKET=$BUCKET,SECRET_KEY=$SECRET_KEY,WEATHER_CACHE_TTL=300,OWNER_COOKIE_SECURE=true,LOG_LEVEL=INFO" \
  --memory=512Mi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=3 \
  --port=8080 \
  --quiet

echo "Deployed: $(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
