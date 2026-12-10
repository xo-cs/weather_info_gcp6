#!/usr/bin/env bash
#
# Render REPORT.md into REPORT.pdf.
# Requires: pandoc and Google Chrome (or Chromium) for the PDF pass.
#
set -euo pipefail

cd "$(dirname "$0")/.."

PANDOC="${PANDOC:-pandoc}"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"

if ! command -v "$PANDOC" >/dev/null 2>&1; then
  echo "pandoc not found. Install it with: brew install pandoc" >&2
  exit 1
fi

if [[ ! -x "$CHROME" ]]; then
  echo "Chrome not found at $CHROME. Set CHROME=/path/to/chrome." >&2
  exit 1
fi

"$PANDOC" REPORT.md \
  --from markdown \
  --to html5 \
  --standalone \
  --css docs/report.css \
  --metadata pagetitle="Skyline Weather: Project Report" \
  --output .report-build.html

"$CHROME" \
  --headless=new \
  --disable-gpu \
  --no-pdf-header-footer \
  --virtual-time-budget=10000 \
  --print-to-pdf=REPORT.pdf \
  "file://$PWD/.report-build.html" >/dev/null 2>&1

rm -f .report-build.html

# Optional footer with page numbers. Skipped when PyMuPDF is not installed.
if "${PYTHON:-python3}" -c "import pymupdf" >/dev/null 2>&1; then
  "${PYTHON:-python3}" - <<'PY'
import pymupdf

doc = pymupdf.open("REPORT.pdf")
total = doc.page_count
color = (0.54, 0.58, 0.61)
for number, page in enumerate(doc, start=1):
    page.insert_text(
        (48, page.rect.height - 26),
        "Skyline Weather: Project Report",
        fontname="helv",
        fontsize=7.5,
        color=color,
    )
    label = f"{number} / {total}"
    width = pymupdf.get_text_length(label, fontname="helv", fontsize=7.5)
    page.insert_text(
        (page.rect.width - 48 - width, page.rect.height - 26),
        label,
        fontname="helv",
        fontsize=7.5,
        color=color,
    )
doc.save("REPORT.stamped.pdf")
doc.close()
PY
  mv REPORT.stamped.pdf REPORT.pdf
else
  echo "Skipped page numbers (install PyMuPDF to add them)."
fi

echo "Wrote REPORT.pdf"
