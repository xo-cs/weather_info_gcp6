#!/usr/bin/env python3
"""Regenerate docs/qr-live.png, the QR code on the closing slide.

Only needed when the live URL changes. Requires segno:

    pip install segno
    python scripts/make_qr.py
"""

import pathlib

import segno

URL = "https://weather-info-325944453813.us-central1.run.app"
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "qr-live.png"

qr = segno.make(URL, error="m")
qr.save(OUT, scale=24, border=2, dark="#000000", light="#ffffff")
print(f"Wrote {OUT} for {URL}")
