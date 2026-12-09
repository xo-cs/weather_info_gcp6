"""JSON API consumed by the dashboard."""

from __future__ import annotations

import io
import logging
import uuid

from flask import Blueprint, current_app, jsonify, request, send_file, url_for

from ..errors import AppError, NotFoundError
from ..owner import get_owner_id
from ..services.storage import filename_for, serialize_export
from ..services.validation import (
    validate_coordinates,
    validate_document_id,
    validate_export_format,
    validate_query,
    validate_unit,
)

logger = logging.getLogger(__name__)

api_bp = Blueprint("api", __name__, url_prefix="/api")

_CONTENT_TYPES = {"json": "application/json", "csv": "text/csv"}


def _repository():
    return current_app.extensions["repository"]


def _storage():
    return current_app.extensions["export_storage"]


def _weather():
    return current_app.extensions["weather_service"]


def _optional_query(value: object, field: str) -> str:
    return validate_query(value, field=field) if value else ""


def _body() -> dict:
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


# ------------------------------------------------------------------ geocoding


@api_bp.get("/geocode")
def geocode():
    query = validate_query(request.args.get("q"))
    results = _weather().search_cities(query)
    return jsonify({"query": query, "results": results})


# ------------------------------------------------------------------- forecast


@api_bp.get("/weather")
def weather_now():
    lat, lon = validate_coordinates(request.args.get("lat"), request.args.get("lon"))
    unit = validate_unit(request.args.get("unit"))
    name = request.args.get("name")
    name = validate_query(name, field="name") if name else None
    country = _optional_query(request.args.get("country"), "country")
    admin1 = _optional_query(request.args.get("admin1"), "admin1")

    payload = _weather().get_forecast(
        lat, lon, unit=unit, name=name, country=country, admin1=admin1
    )

    if name:
        try:
            _repository().record_search(
                get_owner_id(),
                {
                    "query": name,
                    "name": name,
                    "latitude": lat,
                    "longitude": lon,
                    "country": country,
                    "unit": unit,
                },
                current_app.config["MAX_HISTORY"],
            )
        except AppError as exc:  # history is best-effort, weather still renders
            logger.warning("Search history write skipped: %s", exc.message)
    return jsonify(payload)


# ------------------------------------------------------------------ favorites


@api_bp.get("/favorites")
def list_favorites():
    favorites = _repository().list_favorites(
        get_owner_id(), current_app.config["MAX_FAVORITES"]
    )
    return jsonify({"favorites": favorites, "limit": current_app.config["MAX_FAVORITES"]})


@api_bp.post("/favorites")
def add_favorite():
    body = _body()
    lat, lon = validate_coordinates(
        body.get("lat", body.get("latitude")), body.get("lon", body.get("longitude"))
    )
    city = {
        "name": validate_query(body.get("name"), field="name"),
        "country": _optional_query(body.get("country"), "country"),
        "admin1": _optional_query(body.get("admin1"), "admin1"),
        "latitude": lat,
        "longitude": lon,
        "unit": validate_unit(body.get("unit")),
    }
    favorite = _repository().add_favorite(
        get_owner_id(), city, current_app.config["MAX_FAVORITES"]
    )
    return jsonify({"favorite": favorite}), 201


@api_bp.delete("/favorites/<favorite_id>")
def delete_favorite(favorite_id: str):
    resolved = validate_document_id(favorite_id, field="favorite_id")
    _repository().remove_favorite(get_owner_id(), resolved)
    return "", 204


# -------------------------------------------------------------------- history


@api_bp.get("/history")
def history():
    entries = _repository().list_history(
        get_owner_id(), current_app.config["MAX_HISTORY"]
    )
    return jsonify({"history": entries})


# -------------------------------------------------------------------- exports


@api_bp.get("/exports")
def list_exports():
    exports = _repository().list_exports(
        get_owner_id(), current_app.config["MAX_EXPORTS"]
    )
    for item in exports:
        item["download_path"] = url_for("api.download_export", export_id=item["id"])
    return jsonify({"exports": exports})


@api_bp.post("/exports")
def create_export():
    body = _body()
    lat, lon = validate_coordinates(
        body.get("lat", body.get("latitude")), body.get("lon", body.get("longitude"))
    )
    unit = validate_unit(body.get("unit"))
    export_format = validate_export_format(body.get("format", "json"))
    name = body.get("name")
    name = validate_query(name, field="name") if name else None
    country = _optional_query(body.get("country"), "country")
    admin1 = _optional_query(body.get("admin1"), "admin1")

    forecast = _weather().get_forecast(
        lat, lon, unit=unit, name=name, country=country, admin1=admin1
    )
    document, content_type = serialize_export(forecast, export_format)
    export_id = uuid.uuid4().hex
    filename = filename_for(forecast, export_format)
    blob_name = _storage().blob_path(get_owner_id(), export_id, filename)

    _storage().upload(blob_name, document, content_type)
    try:
        meta = _repository().save_export(
            get_owner_id(),
            export_id,
            {
                "blob_name": blob_name,
                "filename": filename,
                "format": export_format,
                "city": forecast["location"]["name"],
                "unit": unit,
                "size_bytes": len(document),
            },
        )
    except AppError:
        # Do not leave an orphaned object behind if metadata cannot be written.
        _storage().delete(blob_name)
        raise

    meta["download_path"] = url_for("api.download_export", export_id=export_id)
    return jsonify({"export": meta}), 201


@api_bp.get("/exports/<export_id>/download")
def download_export(export_id: str):
    resolved = validate_document_id(export_id, field="export_id")
    meta = _repository().get_export(get_owner_id(), resolved)
    if not meta:
        raise NotFoundError("That export does not exist.")
    body = _storage().download(meta["blob_name"])
    return send_file(
        io.BytesIO(body),
        mimetype=_CONTENT_TYPES.get(meta.get("format"), "application/octet-stream"),
        as_attachment=True,
        download_name=meta.get("filename", "weather-export"),
        max_age=0,
    )


@api_bp.delete("/exports/<export_id>")
def delete_export(export_id: str):
    resolved = validate_document_id(export_id, field="export_id")
    meta = _repository().get_export(get_owner_id(), resolved)
    if not meta:
        raise NotFoundError("That export does not exist.")
    _storage().delete(meta["blob_name"])
    _repository().delete_export(get_owner_id(), resolved)
    return "", 204
