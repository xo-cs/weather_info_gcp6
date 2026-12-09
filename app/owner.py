"""Anonymous owner identity.

The project has no login system, so every browser gets a random HttpOnly
cookie. The raw value never reaches Firestore: we store a truncated
HMAC-style hash derived from the cookie plus SECRET_KEY, which keeps
document paths opaque and stops visitors from enumerating each other's data.
"""

from __future__ import annotations

import hashlib
import secrets

from flask import Flask, current_app, g, request

_RAW_ATTR = "owner_cookie_value"
_NEW_ATTR = "owner_is_new"


def _hash_owner(raw_value: str) -> str:
    secret = current_app.config["SECRET_KEY"]
    return hashlib.sha256(f"{raw_value}:{secret}".encode()).hexdigest()[:32]


def get_owner_id() -> str:
    """Owner id for the current request. Populated by before_request."""
    owner_id = g.get("owner_id")
    if not owner_id:  # pragma: no cover - defensive, handlers always run first
        raise RuntimeError("Owner tracking middleware was not initialised")
    return owner_id


def init_owner_tracking(app: Flask) -> None:
    cookie_name = app.config["OWNER_COOKIE_NAME"]

    @app.before_request
    def _resolve_owner() -> None:
        raw = request.cookies.get(cookie_name)
        if not raw:
            raw = secrets.token_hex(16)
            setattr(g, _NEW_ATTR, True)
        setattr(g, _RAW_ATTR, raw)
        g.owner_id = _hash_owner(raw)

    @app.after_request
    def _persist_owner(response):
        if getattr(g, _NEW_ATTR, False):
            response.set_cookie(
                cookie_name,
                getattr(g, _RAW_ATTR),
                max_age=app.config["OWNER_COOKIE_MAX_AGE"],
                httponly=True,
                samesite="Lax",
                secure=app.config["OWNER_COOKIE_SECURE"],
            )
        return response
