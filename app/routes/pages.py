"""Server-rendered pages."""

from __future__ import annotations

from flask import Blueprint, current_app, render_template

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def index():
    return render_template(
        "index.html",
        app_name=current_app.config["APP_NAME"],
        default_unit=current_app.config["DEFAULT_UNIT"],
        max_favorites=current_app.config["MAX_FAVORITES"],
    )
