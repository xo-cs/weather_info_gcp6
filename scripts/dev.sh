#!/usr/bin/env bash
#
# Run the app locally against your real GCP project (Firestore + Cloud Storage).
# Requires: gcloud auth application-default login
#
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example."
  echo "Fill in GOOGLE_CLOUD_PROJECT, EXPORT_BUCKET and SECRET_KEY, then rerun."
  exit 1
fi

if ! gcloud auth application-default print-access-token >/dev/null 2>&1; then
  echo "No Application Default Credentials found."
  echo "Run: gcloud auth application-default login"
  exit 1
fi

echo "Starting on http://localhost:8080 (project: $(grep '^GOOGLE_CLOUD_PROJECT=' .env | cut -d= -f2))"
exec flask --app wsgi:app run --debug --port 8080
