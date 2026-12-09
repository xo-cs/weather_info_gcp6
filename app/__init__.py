"""Application factory."""

from __future__ import annotations

import logging
import os

from flask import Flask

from .config import Config
from .errors import register_error_handlers
from .owner import init_owner_tracking
from .repositories.firestore_repo import FirestoreRepository
from .routes.api import api_bp
from .routes.health import health_bp
from .routes.pages import pages_bp
from .services.storage import ExportStorage
from .services.weather import WeatherService


def _configure_logging() -> None:
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def create_app(
    config_overrides: dict | None = None,
    *,
    repository=None,
    export_storage=None,
    weather_service=None,
) -> Flask:
    """Build the Flask app.

    Dependencies can be injected for tests; in production they are built from
    environment configuration, which keeps a single Firestore/Storage code path.
    """
    _configure_logging()

    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    required = ("SECRET_KEY", "GOOGLE_CLOUD_PROJECT", "EXPORT_BUCKET")
    missing = [name for name in required if not app.config.get(name)]
    if missing and (repository is None or export_storage is None):
        raise RuntimeError(
            "Missing required configuration: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill in your GCP project, or run "
            "scripts/bootstrap_gcp.sh (which sets these on Cloud Run)."
        )

    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024

    app.extensions["repository"] = repository or FirestoreRepository(
        app.config["GOOGLE_CLOUD_PROJECT"]
    )
    app.extensions["export_storage"] = export_storage or ExportStorage(
        app.config["EXPORT_BUCKET"], project=app.config["GOOGLE_CLOUD_PROJECT"]
    )
    app.extensions["weather_service"] = weather_service or WeatherService(
        cache_ttl=app.config["WEATHER_CACHE_TTL"],
        timeout=app.config["WEATHER_HTTP_TIMEOUT"],
    )

    init_owner_tracking(app)
    register_error_handlers(app)

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(health_bp)

    app.logger.info("Skyline Weather ready for project %s", app.config["GOOGLE_CLOUD_PROJECT"])
    return app
