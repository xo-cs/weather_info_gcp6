import json

import pytest


def weather_query(**overrides):
    params = {"lat": 41.2646, "lon": 69.2163, "unit": "metric", "name": "Tashkent"}
    params.update(overrides)
    return params


def test_dashboard_page_renders(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Skyline" in response.data
    assert b"Cloud exports" in response.data


def test_health_reports_dependencies(client):
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "ok"
    assert payload["checks"] == {"firestore": "ok", "cloud_storage": "ok"}


def test_health_degrades_when_firestore_is_down(client, repository, monkeypatch):
    monkeypatch.setattr(repository, "ping", lambda: False)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.get_json()["checks"]["firestore"] == "unavailable"


def test_geocode_returns_matches(client):
    response = client.get("/api/geocode", query_string={"q": "Tashkent"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["query"] == "Tashkent"
    assert payload["results"][0]["name"] == "Tashkent"


def test_geocode_requires_query(client):
    response = client.get("/api/geocode")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"


def test_weather_returns_forecast_and_records_history(client, repository):
    response = client.get("/api/weather", query_string=weather_query())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["location"]["name"] == "Tashkent"
    assert len(payload["hourly"]) == 24
    assert len(payload["daily"]) == 7

    history = [entry for store in repository.stores.values() for entry in store["history"]]
    assert history and history[0]["query"] == "Tashkent"


def test_weather_rejects_missing_coordinates(client):
    response = client.get("/api/weather", query_string={"unit": "metric"})

    assert response.status_code == 400
    assert response.get_json()["error"]["details"]["field"] == "lat"


@pytest.mark.parametrize(
    "overrides",
    [
        {"lat": 91},
        {"lon": -181},
        {"lat": "not-a-number"},
        {"unit": "kelvin"},
    ],
)
def test_weather_rejects_bad_input(client, overrides):
    response = client.get("/api/weather", query_string=weather_query(**overrides))

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"


def test_favorites_lifecycle(client):
    created = client.post(
        "/api/favorites",
        json={"name": "Tashkent", "lat": 41.2646, "lon": 69.2163, "country": "Uzbekistan"},
    )
    assert created.status_code == 201
    favorite = created.get_json()["favorite"]
    assert favorite["name"] == "Tashkent"

    listed = client.get("/api/favorites")
    assert listed.status_code == 200
    assert len(listed.get_json()["favorites"]) == 1
    assert listed.get_json()["limit"] == 2

    deleted = client.delete(f"/api/favorites/{favorite['id']}")
    assert deleted.status_code == 204
    assert client.get("/api/favorites").get_json()["favorites"] == []


def test_duplicate_favorite_is_rejected(client):
    payload = {"name": "Tashkent", "lat": 41.2646, "lon": 69.2163}
    assert client.post("/api/favorites", json=payload).status_code == 201

    response = client.post("/api/favorites", json=payload)

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "conflict"


def test_favorite_limit_is_enforced(client):
    first = client.post("/api/favorites", json={"name": "Tashkent", "lat": 41.26, "lon": 69.21})
    second = client.post("/api/favorites", json={"name": "Samarkand", "lat": 39.65, "lon": 66.96})
    third = client.post("/api/favorites", json={"name": "London", "lat": 51.5, "lon": -0.12})

    assert first.status_code == 201
    assert second.status_code == 201
    assert third.status_code == 409
    assert third.get_json()["error"]["details"]["limit"] == 2


def test_favorites_are_isolated_per_browser(app, client):
    client.post("/api/favorites", json={"name": "Tashkent", "lat": 41.26, "lon": 69.21})

    other_client = app.test_client()

    assert other_client.get("/api/favorites").get_json()["favorites"] == []


def test_favorite_with_invalid_id_is_rejected(client):
    response = client.delete("/api/favorites/short")

    assert response.status_code == 400


def test_history_respects_limit(client):
    for index in range(5):
        response = client.get(
            "/api/weather",
            query_string=weather_query(lat=41.26 + index, name=f"City {index}"),
        )
        assert response.status_code == 200

    history = client.get("/api/history").get_json()["history"]

    assert len(history) == 3
    assert history[0]["name"] == "City 4"


def test_export_json_roundtrip(client, storage):
    created = client.post(
        "/api/exports",
        json={"lat": 41.2646, "lon": 69.2163, "unit": "metric", "format": "json", "name": "Tashkent"},
    )

    assert created.status_code == 201
    export = created.get_json()["export"]
    assert export["format"] == "json"
    assert export["filename"].endswith(".json")
    assert len(storage.blobs) == 1

    listed = client.get("/api/exports").get_json()["exports"]
    assert len(listed) == 1
    assert listed[0]["download_path"] == f"/api/exports/{export['id']}/download"

    download = client.get(f"/api/exports/{export['id']}/download")
    assert download.status_code == 200
    assert download.mimetype == "application/json"
    assert "attachment" in download.headers["Content-Disposition"]
    document = json.loads(download.data)
    assert document["location"]["name"] == "Tashkent"
    assert document["source"] == "Open-Meteo"


def test_export_csv_roundtrip(client, storage):
    created = client.post(
        "/api/exports",
        json={"lat": 41.2646, "lon": 69.2163, "unit": "metric", "format": "csv", "name": "Tashkent"},
    )

    assert created.status_code == 201
    export = created.get_json()["export"]
    download = client.get(f"/api/exports/{export['id']}/download")

    assert download.mimetype == "text/csv"
    header = download.data.decode().splitlines()[0]
    assert header.startswith("date,description,temp_max,temp_min")
    assert len(download.data.decode().splitlines()) == 8  # header + 7 days


def test_export_delete_removes_blob_and_metadata(client, storage):
    created = client.post(
        "/api/exports",
        json={"lat": 41.26, "lon": 69.21, "format": "json", "name": "Tashkent"},
    )
    export = created.get_json()["export"]

    deleted = client.delete(f"/api/exports/{export['id']}")

    assert deleted.status_code == 204
    assert storage.blobs == {}
    assert client.get("/api/exports").get_json()["exports"] == []


def test_export_rejects_bad_format(client):
    response = client.post(
        "/api/exports",
        json={"lat": 41.26, "lon": 69.21, "format": "pdf", "name": "Tashkent"},
    )

    assert response.status_code == 400
    assert response.get_json()["error"]["details"]["field"] == "format"


def test_missing_export_returns_404(client):
    response = client.get("/api/exports/abcdef012345/download")

    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_unknown_api_route_returns_json_404(client):
    response = client.get("/api/nope")

    assert response.status_code == 404
    assert response.is_json
    assert response.get_json()["error"]["code"] == "not_found"


def test_unknown_page_returns_html_404(client):
    response = client.get("/nope")

    assert response.status_code == 404
    assert b"Back to the dashboard" in response.data


def test_health_alias_with_trailing_slash(client):
    # /healthz (no slash) is intercepted by Cloud Run's frontend; /healthz/ is not.
    response = client.get("/healthz/")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"
