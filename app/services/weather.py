"""Open-Meteo client: geocoding, forecast, caching and error translation."""

from __future__ import annotations

import copy
import logging
import threading
import time
from datetime import UTC, datetime
from typing import Any

import requests

from ..errors import UpstreamError, UpstreamTimeout
from . import weather_codes

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

_CURRENT_FIELDS = (
    "temperature_2m",
    "relative_humidity_2m",
    "apparent_temperature",
    "is_day",
    "precipitation",
    "rain",
    "weather_code",
    "cloud_cover",
    "pressure_msl",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
)

_HOURLY_FIELDS = (
    "temperature_2m",
    "precipitation_probability",
    "weather_code",
    "wind_speed_10m",
)

_DAILY_FIELDS = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "sunrise",
    "sunset",
    "uv_index_max",
    "wind_speed_10m_max",
)

_COMPASS = (
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
)


def _value(series: Any, index: int) -> Any:
    """Safe list index for Open-Meteo's parallel arrays."""
    if not isinstance(series, list) or index >= len(series):
        return None
    return series[index]


def _compass_label(degrees: Any) -> str:
    try:
        angle = float(degrees) % 360
    except (TypeError, ValueError):
        return "—"
    return _COMPASS[int((angle + 11.25) // 22.5) % 16]


class WeatherService:
    """Thin, testable wrapper around the two Open-Meteo endpoints."""

    def __init__(
        self,
        *,
        cache_ttl: int = 300,
        timeout: float = 6.0,
        session: requests.Session | None = None,
    ) -> None:
        self.cache_ttl = cache_ttl
        self.timeout = (min(timeout, 5.0), timeout)
        self._session = session or requests.Session()
        self._cache: dict[tuple, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ HTTP

    def _request(self, url: str, params: dict) -> dict:
        last_timeout: requests.Timeout | None = None
        for attempt in (1, 2):
            try:
                response = self._session.get(url, params=params, timeout=self.timeout)
                if response.status_code >= 500 and attempt == 1:
                    logger.info("Open-Meteo 5xx (%s), retrying", response.status_code)
                    continue
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise UpstreamError("Weather service returned an unexpected payload.")
                return payload
            except requests.Timeout as exc:
                last_timeout = exc
                logger.info("Open-Meteo timeout, attempt %s", attempt)
                continue
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else "unknown"
                raise UpstreamError(
                    f"Weather service rejected the request (HTTP {status})."
                ) from exc
            except requests.RequestException as exc:
                raise UpstreamError("Could not reach the weather service.") from exc
            except ValueError as exc:
                raise UpstreamError("Weather service returned an unreadable response.") from exc
        raise UpstreamTimeout() from last_timeout

    # -------------------------------------------------------------- geocoding

    def search_cities(self, query: str, *, limit: int = 8) -> list[dict]:
        payload = self._request(
            GEOCODE_URL,
            {
                "name": query,
                "count": max(1, min(limit, 10)),
                "language": "en",
                "format": "json",
            },
        )
        results = payload.get("results") or []
        cities: list[dict] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            lat, lon = item.get("latitude"), item.get("longitude")
            if lat is None or lon is None:
                continue
            label_parts = [item.get("name"), item.get("admin1"), item.get("country")]
            cities.append(
                {
                    "name": item.get("name") or "Unknown",
                    "country": item.get("country") or "",
                    "country_code": item.get("country_code") or "",
                    "admin1": item.get("admin1") or "",
                    "latitude": round(float(lat), 4),
                    "longitude": round(float(lon), 4),
                    "label": ", ".join(part for part in label_parts if part),
                    "timezone": item.get("timezone") or "",
                }
            )
        return cities

    # --------------------------------------------------------------- forecast

    def get_forecast(
        self,
        lat: float,
        lon: float,
        *,
        unit: str = "metric",
        name: str | None = None,
        country: str | None = None,
        admin1: str | None = None,
    ) -> dict:
        key = (round(lat, 3), round(lon, 3), unit)
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "current": ",".join(_CURRENT_FIELDS),
            "hourly": ",".join(_HOURLY_FIELDS),
            "daily": ",".join(_DAILY_FIELDS),
            "timezone": "auto",
            "forecast_days": 7,
        }
        if unit == "imperial":
            params.update(
                {
                    "temperature_unit": "fahrenheit",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                }
            )

        raw = self._request(FORECAST_URL, params)
        payload = self._normalize(
            raw, lat=lat, lon=lon, unit=unit, name=name, country=country, admin1=admin1
        )
        self._cache_set(key, payload)
        return payload

    # ------------------------------------------------------------ normalising

    def _normalize(
        self,
        raw: dict,
        *,
        lat: float,
        lon: float,
        unit: str,
        name: str | None,
        country: str | None,
        admin1: str | None,
    ) -> dict:
        current_raw = raw.get("current") or {}
        hourly_raw = raw.get("hourly") or {}
        daily_raw = raw.get("daily") or {}

        is_day = bool(current_raw.get("is_day", 1))
        label, icon = weather_codes.describe(current_raw.get("weather_code"), is_day=is_day)

        current = {
            "time": current_raw.get("time"),
            "temperature": current_raw.get("temperature_2m"),
            "apparent_temperature": current_raw.get("apparent_temperature"),
            "humidity": current_raw.get("relative_humidity_2m"),
            "precipitation": current_raw.get("precipitation"),
            "cloud_cover": current_raw.get("cloud_cover"),
            "pressure": current_raw.get("pressure_msl"),
            "wind_speed": current_raw.get("wind_speed_10m"),
            "wind_gusts": current_raw.get("wind_gusts_10m"),
            "wind_direction": current_raw.get("wind_direction_10m"),
            "wind_direction_label": _compass_label(current_raw.get("wind_direction_10m")),
            "weather_code": current_raw.get("weather_code"),
            "description": label,
            "icon": icon,
            "is_day": is_day,
        }

        now = current_raw.get("time") or ""
        hourly_times = hourly_raw.get("time") or []
        if isinstance(hourly_times, list) and now:
            start = next(
                (i for i, stamp in enumerate(hourly_times) if str(stamp) >= now), 0
            )
        else:
            start = 0

        hourly: list[dict] = []
        for offset in range(24):
            index = start + offset
            stamp = _value(hourly_times, index)
            if stamp is None:
                break
            code = _value(hourly_raw.get("weather_code"), index)
            hour_label, hour_icon = weather_codes.describe(code, is_day=index < 20)
            hourly.append(
                {
                    "time": stamp,
                    "temperature": _value(hourly_raw.get("temperature_2m"), index),
                    "precipitation_probability": _value(
                        hourly_raw.get("precipitation_probability"), index
                    ),
                    "wind_speed": _value(hourly_raw.get("wind_speed_10m"), index),
                    "weather_code": code,
                    "description": hour_label,
                    "icon": hour_icon,
                }
            )

        daily: list[dict] = []
        for index, date in enumerate(daily_raw.get("time") or []):
            code = _value(daily_raw.get("weather_code"), index)
            day_label, day_icon = weather_codes.describe(code, is_day=True)
            daily.append(
                {
                    "date": date,
                    "weather_code": code,
                    "description": day_label,
                    "icon": day_icon,
                    "temp_max": _value(daily_raw.get("temperature_2m_max"), index),
                    "temp_min": _value(daily_raw.get("temperature_2m_min"), index),
                    "precipitation_sum": _value(daily_raw.get("precipitation_sum"), index),
                    "precipitation_probability": _value(
                        daily_raw.get("precipitation_probability_max"), index
                    ),
                    "sunrise": _value(daily_raw.get("sunrise"), index),
                    "sunset": _value(daily_raw.get("sunset"), index),
                    "uv_index": _value(daily_raw.get("uv_index_max"), index),
                    "wind_max": _value(daily_raw.get("wind_speed_10m_max"), index),
                }
            )

        units = (
            {"temperature": "°F", "wind": "mph", "precipitation": "in"}
            if unit == "imperial"
            else {"temperature": "°C", "wind": "km/h", "precipitation": "mm"}
        )

        return {
            "location": {
                "name": name or "Selected location",
                "country": country or "",
                "admin1": admin1 or "",
                "latitude": lat,
                "longitude": lon,
                "timezone": raw.get("timezone") or "",
            },
            "unit": unit,
            "units": units,
            "current": current,
            "hourly": hourly,
            "daily": daily,
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }

    # ------------------------------------------------------------------ cache

    def _cache_get(self, key: tuple) -> dict | None:
        with self._lock:
            entry = self._cache.get(key)
            if not entry:
                return None
            expires_at, payload = entry
            if expires_at <= time.monotonic():
                self._cache.pop(key, None)
                return None
            return copy.deepcopy(payload)

    def _cache_set(self, key: tuple, payload: dict) -> None:
        with self._lock:
            if len(self._cache) > 128:
                self._cache.clear()
            self._cache[key] = (time.monotonic() + self.cache_ttl, copy.deepcopy(payload))
