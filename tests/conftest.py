"""Shared fixtures: a fake repository/storage/weather layer.

These doubles exist only in the test suite. The production app has a single
Firestore + Cloud Storage code path.
"""

from __future__ import annotations

import copy
from collections import defaultdict
from datetime import UTC, datetime

import pytest

from app import create_app
from app.errors import ConflictError, NotFoundError
from app.repositories.base import CityRepository


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


CANNED_WEATHER = {
    "location": {
        "name": "Tashkent",
        "country": "Uzbekistan",
        "admin1": "Tashkent",
        "latitude": 41.2646,
        "longitude": 69.2163,
        "timezone": "Asia/Tashkent",
    },
    "unit": "metric",
    "units": {"temperature": "°C", "wind": "km/h", "precipitation": "mm"},
    "current": {
        "time": "2026-12-10T14:00",
        "temperature": 7.4,
        "apparent_temperature": 4.9,
        "humidity": 61,
        "precipitation": 0.0,
        "cloud_cover": 22,
        "pressure": 1021.4,
        "wind_speed": 12.3,
        "wind_gusts": 26.0,
        "wind_direction": 310,
        "wind_direction_label": "NW",
        "weather_code": 0,
        "description": "Clear sky",
        "icon": "☀️",
        "is_day": True,
    },
    "hourly": [
        {
            "time": f"2026-12-10T{hour:02d}:00",
            "temperature": 7.0 + hour * 0.1,
            "precipitation_probability": hour * 2,
            "wind_speed": 10.0,
            "weather_code": 0,
            "description": "Clear sky",
            "icon": "☀️",
        }
        for hour in range(24)
    ],
    "daily": [
        {
            "date": f"2026-12-{10 + index:02d}",
            "weather_code": 0,
            "description": "Clear sky",
            "icon": "☀️",
            "temp_max": 9.0 + index,
            "temp_min": 1.0 + index,
            "precipitation_sum": 0.0,
            "precipitation_probability": 5 * index,
            "sunrise": "2026-12-10T07:32",
            "sunset": "2026-12-10T16:58",
            "uv_index": 1.8,
            "wind_max": 15.0,
        }
        for index in range(7)
    ],
    "fetched_at": "2026-12-10T09:00:00+00:00",
}


class FakeRepository(CityRepository):
    def __init__(self) -> None:
        self.stores: dict[str, dict] = defaultdict(
            lambda: {"favorites": {}, "history": [], "exports": {}}
        )
        self._sequence = 0

    def _next_id(self, prefix: str) -> str:
        self._sequence += 1
        return f"{prefix}{self._sequence:08d}"

    def _store(self, owner_id: str) -> dict:
        return self.stores[owner_id]

    def list_favorites(self, owner_id: str, limit: int = 10) -> list[dict]:
        favorites = sorted(
            self._store(owner_id)["favorites"].values(), key=lambda item: item["created_at"]
        )
        return copy.deepcopy(favorites[:limit])

    def add_favorite(self, owner_id: str, city: dict, limit: int = 10) -> dict:
        store = self._store(owner_id)
        if len(store["favorites"]) >= limit:
            raise ConflictError(
                f"You can save up to {limit} cities.", details={"limit": limit}
            )
        for favorite in store["favorites"].values():
            if (
                round(float(favorite["latitude"]), 3) == round(float(city["latitude"]), 3)
                and round(float(favorite["longitude"]), 3) == round(float(city["longitude"]), 3)
            ):
                raise ConflictError("Already saved.")
        favorite = {
            "id": self._next_id("fav"),
            "created_at": _now(),
            **city,
        }
        store["favorites"][favorite["id"]] = favorite
        return copy.deepcopy(favorite)

    def remove_favorite(self, owner_id: str, favorite_id: str) -> None:
        store = self._store(owner_id)
        if favorite_id not in store["favorites"]:
            raise NotFoundError("That saved city no longer exists.")
        del store["favorites"][favorite_id]

    def record_search(self, owner_id: str, entry: dict, limit: int = 10) -> None:
        store = self._store(owner_id)
        store["history"].insert(0, {"id": self._next_id("hist"), "created_at": _now(), **entry})
        del store["history"][limit:]

    def list_history(self, owner_id: str, limit: int = 10) -> list[dict]:
        return copy.deepcopy(self._store(owner_id)["history"][:limit])

    def save_export(self, owner_id: str, export_id: str, meta: dict) -> dict:
        record = {"id": export_id, "created_at": _now(), **meta}
        self._store(owner_id)["exports"][export_id] = record
        return copy.deepcopy(record)

    def list_exports(self, owner_id: str, limit: int = 10) -> list[dict]:
        exports = sorted(
            self._store(owner_id)["exports"].values(),
            key=lambda item: item["created_at"],
            reverse=True,
        )
        return copy.deepcopy(exports[:limit])

    def get_export(self, owner_id: str, export_id: str) -> dict | None:
        record = self._store(owner_id)["exports"].get(export_id)
        return copy.deepcopy(record) if record else None

    def delete_export(self, owner_id: str, export_id: str) -> dict | None:
        record = self._store(owner_id)["exports"].pop(export_id, None)
        return copy.deepcopy(record) if record else None

    def ping(self) -> bool:
        return True


class FakeStorage:
    def __init__(self) -> None:
        self.blobs: dict[str, tuple[bytes, str]] = {}
        self.deleted: list[str] = []

    def upload(self, blob_name: str, body: bytes, content_type: str) -> None:
        self.blobs[blob_name] = (body, content_type)

    def download(self, blob_name: str) -> bytes:
        if blob_name not in self.blobs:
            raise NotFoundError("Missing blob")
        return self.blobs[blob_name][0]

    def delete(self, blob_name: str) -> None:
        self.blobs.pop(blob_name, None)
        self.deleted.append(blob_name)

    def ping(self) -> bool:
        return True

    def blob_path(self, owner_id: str, export_id: str, filename: str) -> str:
        return f"exports/{owner_id}/{export_id}-{filename}"


class FakeWeather:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def search_cities(self, query: str, *, limit: int = 8) -> list[dict]:
        return [
            {
                "name": "Tashkent",
                "country": "Uzbekistan",
                "country_code": "UZ",
                "admin1": "Tashkent",
                "latitude": 41.2646,
                "longitude": 69.2163,
                "label": "Tashkent, Tashkent, Uzbekistan",
                "timezone": "Asia/Tashkent",
            }
        ]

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
        self.calls.append({"lat": lat, "lon": lon, "unit": unit, "name": name})
        payload = copy.deepcopy(CANNED_WEATHER)
        payload["location"].update(
            {
                "name": name or payload["location"]["name"],
                "country": country or payload["location"]["country"],
                "admin1": admin1 or payload["location"]["admin1"],
                "latitude": lat,
                "longitude": lon,
            }
        )
        payload["unit"] = unit
        if unit == "imperial":
            payload["units"] = {"temperature": "°F", "wind": "mph", "precipitation": "in"}
        return payload


@pytest.fixture()
def repository() -> FakeRepository:
    return FakeRepository()


@pytest.fixture()
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture()
def weather() -> FakeWeather:
    return FakeWeather()


@pytest.fixture()
def app(repository, storage, weather):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "GOOGLE_CLOUD_PROJECT": "test-project",
            "EXPORT_BUCKET": "test-bucket",
            "OWNER_COOKIE_SECURE": False,
            "MAX_FAVORITES": 2,
            "MAX_HISTORY": 3,
            "MAX_EXPORTS": 5,
        },
        repository=repository,
        export_storage=storage,
        weather_service=weather,
    )


@pytest.fixture()
def client(app):
    return app.test_client()
