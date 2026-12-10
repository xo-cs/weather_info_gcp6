#!/usr/bin/env bash
#
# Render docs/slides.html into PRESENTATION.pdf (7 slides, 16:9, monochrome).
# Requires Google Chrome or Chromium.
#
set -euo pipefail

cd "$(dirname "$0")/.."

CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"

if [[ ! -x "$CHROME" ]]; then
  echo "Chrome not found at $CHROME. Set CHROME=/path/to/chrome." >&2
  exit 1
fi

"$CHROME" \
  --headless=new \
  --disable-gpu \
  --no-pdf-header-footer \
  --virtual-time-budget=8000 \
  --print-to-pdf=PRESENTATION.pdf \
  "file://$PWD/docs/slides.html" >/dev/null 2>&1

echo "Wrote PRESENTATION.pdf"
