"""Input validation for every value that crosses the HTTP boundary.

Each validator raises ValidationError with a field-specific message so the UI
can point at the exact input that failed.
"""

from __future__ import annotations

import math
import re

from ..errors import ValidationError

ALLOWED_UNITS = ("metric", "imperial")
ALLOWED_EXPORT_FORMATS = ("json", "csv")

_QUERY_MAX_LENGTH = 80
# Letters (incl. accents), digits, spaces and a few separators. No control chars.
_QUERY_PATTERN = re.compile(r"^[\w\s'.,\-()/]+$", re.UNICODE)


def validate_query(raw: object, *, field: str = "q") -> str:
    """A human place name: trimmed, length-bounded, printable."""
    if raw is None:
        raise ValidationError("A city name is required.", details={"field": field})
    if not isinstance(raw, str):
        raise ValidationError("City name must be text.", details={"field": field})
    if any(ord(char) < 32 or ord(char) == 127 for char in raw):
        raise ValidationError(
            "City name contains control characters.", details={"field": field}
        )

    cleaned = " ".join(raw.split())
    if not cleaned:
        raise ValidationError("City name cannot be empty.", details={"field": field})
    if len(cleaned) > _QUERY_MAX_LENGTH:
        raise ValidationError(
            f"City name must be {_QUERY_MAX_LENGTH} characters or fewer.",
            details={"field": field, "max_length": _QUERY_MAX_LENGTH},
        )
    if not _QUERY_PATTERN.match(cleaned):
        raise ValidationError(
            "City name contains unsupported characters.",
            details={"field": field},
        )
    return cleaned


def _coordinate(raw: object, *, field: str, low: float, high: float) -> float:
    if raw is None or raw == "":
        raise ValidationError(f"{field} is required.", details={"field": field})
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a number.", details={"field": field}) from exc
    if not math.isfinite(value):
        raise ValidationError(f"{field} must be a finite number.", details={"field": field})
    if value < low or value > high:
        raise ValidationError(
            f"{field} must be between {low:g} and {high:g}.",
            details={"field": field, "min": low, "max": high},
        )
    return round(value, 4)


def validate_coordinates(lat: object, lon: object) -> tuple[float, float]:
    return (
        _coordinate(lat, field="lat", low=-90.0, high=90.0),
        _coordinate(lon, field="lon", low=-180.0, high=180.0),
    )


def validate_unit(raw: object, *, default: str = "metric") -> str:
    if raw is None or raw == "":
        return default
    if not isinstance(raw, str):
        raise ValidationError("Unit must be 'metric' or 'imperial'.", details={"field": "unit"})
    unit = raw.strip().lower()
    if unit not in ALLOWED_UNITS:
        raise ValidationError(
            "Unit must be 'metric' or 'imperial'.",
            details={"field": "unit", "allowed": list(ALLOWED_UNITS)},
        )
    return unit


def validate_export_format(raw: object) -> str:
    if not isinstance(raw, str) or raw.strip().lower() not in ALLOWED_EXPORT_FORMATS:
        raise ValidationError(
            "Format must be 'json' or 'csv'.",
            details={"field": "format", "allowed": list(ALLOWED_EXPORT_FORMATS)},
        )
    return raw.strip().lower()


def validate_document_id(raw: object, *, field: str = "id") -> str:
    """Firestore document ids are short alphanumerics in this app."""
    if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9]{8,64}", raw):
        raise ValidationError("Invalid identifier.", details={"field": field})
    return raw
