"""Typed application errors plus the shared Flask error handlers.

Every failure the user can hit is mapped to a predictable HTTP status and a
JSON envelope: {"error": {"code": "...", "message": "...", "details": {...}}}
"""

from __future__ import annotations

import logging

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    status_code = 500
    code = "internal_error"
    message = "Something went wrong."

    def __init__(self, message: str | None = None, *, details: dict | None = None):
        if message:
            self.message = message
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict:
        error: dict = {"code": self.code, "message": self.message}
        if self.details:
            error["details"] = self.details
        return {"error": error}


class ValidationError(AppError):
    status_code = 400
    code = "validation_error"
    message = "Please check the values you entered."


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    message = "That item does not exist."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    message = "That action conflicts with an existing item."


class UpstreamError(AppError):
    status_code = 502
    code = "upstream_error"
    message = "The weather service is unavailable right now."


class UpstreamTimeout(UpstreamError):
    status_code = 504
    code = "upstream_timeout"
    message = "The weather service took too long to respond. Please retry."


class DependencyUnavailable(AppError):
    status_code = 503
    code = "dependency_unavailable"
    message = "Google Cloud storage is temporarily unavailable."


def wants_json() -> bool:
    if request.path.startswith("/api/") or request.path in {"/health", "/healthz/"}:
        return True
    best = request.accept_mimetypes.best
    return bool(best and best == "application/json")


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def _handle_app_error(err: AppError):
        if err.status_code >= 500:
            logger.warning("%s: %s", type(err).__name__, err.message)
        if wants_json():
            return jsonify(err.to_dict()), err.status_code
        return render_template("error.html", error=err), err.status_code

    @app.errorhandler(HTTPException)
    def _handle_http_error(err: HTTPException):
        mapped = {
            400: ValidationError,
            404: NotFoundError,
            405: ValidationError,
        }.get(err.code or 0)
        app_error = mapped(err.description) if mapped else NotFoundError("The page you requested is not available.")
        if not wants_json():
            return render_template("error.html", error=app_error), err.code
        payload = {"error": {"code": app_error.code, "message": app_error.message}}
        return jsonify(payload), err.code

    @app.errorhandler(Exception)
    def _handle_unexpected(err: Exception):
        logger.exception("Unhandled exception on %s", request.path)
        fallback = AppError("An unexpected error occurred. The team has been notified.")
        if wants_json():
            return jsonify(fallback.to_dict()), 500
        return render_template("error.html", error=fallback), 500
