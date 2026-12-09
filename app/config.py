"""Environment-driven configuration.

Everything the app needs to reach Google Cloud is read from the environment so
the same container runs locally (ADC) and on Cloud Run without code changes.
"""

from __future__ import annotations

import os


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a number, got {raw!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Default configuration. Values may be overridden via create_app()."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "")

    # Google Cloud
    GOOGLE_CLOUD_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    EXPORT_BUCKET = os.environ.get("EXPORT_BUCKET", "")

    # Weather client
    WEATHER_CACHE_TTL = _env_int("WEATHER_CACHE_TTL", 300)
    WEATHER_HTTP_TIMEOUT = _env_float("WEATHER_HTTP_TIMEOUT", 6.0)

    # Product limits
    MAX_FAVORITES = _env_int("MAX_FAVORITES", 10)
    MAX_HISTORY = _env_int("MAX_HISTORY", 10)
    MAX_EXPORTS = _env_int("MAX_EXPORTS", 10)

    # Anonymous owner cookie
    OWNER_COOKIE_NAME = "weather_owner"
    OWNER_COOKIE_MAX_AGE = 60 * 60 * 24 * 365
    OWNER_COOKIE_SECURE = _env_bool("OWNER_COOKIE_SECURE", True)

    # Informational payload for the browser
    DEFAULT_UNIT = "metric"
    APP_NAME = "Skyline Weather"
