import pytest
import requests

from app.errors import UpstreamError, UpstreamTimeout
from app.services.weather import WeatherService


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self._payload = payload if payload is not None else {}
        self.status_code = status_code
        self.request = None

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(f"HTTP {self.status_code}")
            error.response = self
            raise error


class FakeSession:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        if not self.outcomes:
            raise AssertionError("Unexpected extra HTTP call")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def raw_forecast(current_time="2026-12-10T14:00"):
    hours = [f"2026-12-{10 + hour // 24:02d}T{hour % 24:02d}:00" for hour in range(48)]
    return {
        "timezone": "Asia/Tashkent",
        "current": {
            "time": current_time,
            "temperature_2m": 7.4,
            "relative_humidity_2m": 61,
            "apparent_temperature": 4.9,
            "is_day": 1,
            "precipitation": 0.0,
            "weather_code": 0,
            "cloud_cover": 22,
            "pressure_msl": 1021.4,
            "wind_speed_10m": 12.3,
            "wind_direction_10m": 310,
            "wind_gusts_10m": 26.0,
        },
        "hourly": {
            "time": hours,
            "temperature_2m": [7.0] * 48,
            "precipitation_probability": [5] * 48,
            "weather_code": [0] * 48,
            "wind_speed_10m": [11.0] * 48,
        },
        "daily": {
            "time": [f"2026-12-{10 + day:02d}" for day in range(7)],
            "weather_code": [0] * 7,
            "temperature_2m_max": [9.0] * 7,
            "temperature_2m_min": [1.0] * 7,
            "precipitation_sum": [0.0] * 7,
            "precipitation_probability_max": [10] * 7,
            "sunrise": ["2026-12-10T07:32"] * 7,
            "sunset": ["2026-12-10T16:58"] * 7,
            "uv_index_max": [1.8] * 7,
            "wind_speed_10m_max": [15.0] * 7,
        },
    }


def service_with(*outcomes, **kwargs):
    session = FakeSession(outcomes)
    return WeatherService(session=session, **kwargs), session


def test_geocode_normalises_results():
    payload = {
        "results": [
            {
                "name": "Tashkent",
                "country": "Uzbekistan",
                "country_code": "UZ",
                "admin1": "Tashkent",
                "latitude": 41.2646,
                "longitude": 69.2163,
                "timezone": "Asia/Tashkent",
            },
            {"name": "Broken entry"},
        ]
    }
    service, session = service_with(FakeResponse(payload))

    cities = service.search_cities("Tashkent")

    assert len(cities) == 1
    assert cities[0]["label"] == "Tashkent, Tashkent, Uzbekistan"
    assert session.calls[0]["params"]["count"] == 8


def test_geocode_without_results_is_empty():
    service, _ = service_with(FakeResponse({}))
    assert service.search_cities("Atlantis") == []


def test_forecast_normalisation_slices_next_24_hours():
    service, _ = service_with(FakeResponse(raw_forecast()))

    forecast = service.get_forecast(41.26, 69.21, name="Tashkent", country="Uzbekistan")

    assert forecast["location"]["name"] == "Tashkent"
    assert forecast["units"] == {"temperature": "°C", "wind": "km/h", "precipitation": "mm"}
    assert len(forecast["hourly"]) == 24
    assert forecast["hourly"][0]["time"] == "2026-12-10T14:00"
    assert len(forecast["daily"]) == 7
    assert forecast["current"]["description"] == "Clear sky"
    assert forecast["current"]["wind_direction_label"] == "NW"


def test_imperial_units_are_requested_from_upstream():
    service, session = service_with(FakeResponse(raw_forecast()), FakeResponse(raw_forecast()))

    service.get_forecast(41.26, 69.21, unit="imperial", name="Tashkent")

    params = session.calls[0]["params"]
    assert params["temperature_unit"] == "fahrenheit"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"


def test_cache_prevents_second_http_call():
    service, session = service_with(FakeResponse(raw_forecast()))

    service.get_forecast(41.26, 69.21, unit="metric", name="Tashkent")
    service.get_forecast(41.26, 69.21, unit="metric", name="Tashkent")

    assert len(session.calls) == 1


def test_cache_is_per_unit():
    service, session = service_with(FakeResponse(raw_forecast()), FakeResponse(raw_forecast()))

    service.get_forecast(41.26, 69.21, unit="metric", name="Tashkent")
    service.get_forecast(41.26, 69.21, unit="imperial", name="Tashkent")

    assert len(session.calls) == 2


def test_timeout_retries_then_raises():
    service, session = service_with(requests.Timeout(), requests.Timeout())

    with pytest.raises(UpstreamTimeout):
        service.get_forecast(41.26, 69.21, name="Tashkent")

    assert len(session.calls) == 2


def test_server_error_is_retried_once():
    service, session = service_with(FakeResponse({}, status_code=503), FakeResponse(raw_forecast()))

    forecast = service.get_forecast(41.26, 69.21, name="Tashkent")

    assert forecast["location"]["name"] == "Tashkent"
    assert len(session.calls) == 2


def test_http_error_becomes_upstream_error():
    service, _ = service_with(FakeResponse({}, status_code=400))

    with pytest.raises(UpstreamError) as excinfo:
        service.search_cities("Tashkent")

    assert excinfo.value.status_code == 502


def test_connection_error_becomes_upstream_error():
    service, _ = service_with(requests.ConnectionError())

    with pytest.raises(UpstreamError):
        service.search_cities("Tashkent")


def test_garbage_payload_becomes_upstream_error():
    class Garbage(FakeResponse):
        def json(self):
            raise ValueError("not json")

    service, _ = service_with(Garbage())

    with pytest.raises(UpstreamError):
        service.search_cities("Tashkent")
