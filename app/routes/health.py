"""Cloud Run health probe."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
@health_bp.get("/healthz/")
def health():
    """Health probe.

    Cloud Run's frontend reserves paths ending in "z", so the canonical route is
    /health. The trailing-slash alias is kept for tooling that expects /healthz/
    (with the slash it is no longer an exact reserved path).
    """
    repository = current_app.extensions["repository"]
    storage = current_app.extensions["export_storage"]
    firestore_ok = repository.ping()
    storage_ok = storage.ping()
    healthy = firestore_ok and storage_ok
    return (
        jsonify(
            {
                "status": "ok" if healthy else "degraded",
                "checks": {
                    "firestore": "ok" if firestore_ok else "unavailable",
                    "cloud_storage": "ok" if storage_ok else "unavailable",
                },
                "project": current_app.config.get("GOOGLE_CLOUD_PROJECT"),
            }
        ),
        200 if healthy else 503,
    )
