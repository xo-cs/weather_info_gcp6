"""Firestore-backed repository.

Data layout (per anonymous owner):

    owners/{owner_id}/favorites/{favorite_id}
    owners/{owner_id}/history/{history_id}
    owners/{owner_id}/exports/{export_id}

Nesting everything under the hashed owner id keeps reads cheap, avoids
cross-owner queries entirely, and makes cleanup a single-parent delete.
"""

from __future__ import annotations

import logging
from datetime import datetime

from google.cloud import firestore

from ..errors import ConflictError, DependencyUnavailable, NotFoundError
from .base import CityRepository

logger = logging.getLogger(__name__)

_TIMEOUT = 10.0


def _serialize(snapshot) -> dict:
    data = snapshot.to_dict() or {}
    payload: dict = {"id": snapshot.id}
    for key, value in data.items():
        if isinstance(value, datetime):
            payload[key] = value.isoformat(timespec="seconds")
        else:
            payload[key] = value
    return payload


class FirestoreRepository(CityRepository):
    def __init__(self, project: str) -> None:
        self._client = firestore.Client(project=project)

    # ------------------------------------------------------------- internals

    def _owner(self, owner_id: str):
        return self._client.collection("owners").document(owner_id)

    def _collection(self, owner_id: str, name: str):
        return self._owner(owner_id).collection(name)

    # ------------------------------------------------------------- favorites

    def list_favorites(self, owner_id: str, limit: int = 10) -> list[dict]:
        try:
            query = (
                self._collection(owner_id, "favorites")
                .order_by("created_at")
                .limit(limit)
            )
            return [_serialize(doc) for doc in query.stream(timeout=_TIMEOUT)]
        except Exception as exc:
            logger.exception("Firestore favorites read failed")
            raise DependencyUnavailable("Could not load saved cities from Firestore.") from exc

    def add_favorite(self, owner_id: str, city: dict, limit: int = 10) -> dict:
        collection = self._collection(owner_id, "favorites")
        try:
            existing = [_serialize(doc) for doc in collection.stream(timeout=_TIMEOUT)]
            if len(existing) >= limit:
                raise ConflictError(
                    f"You can save up to {limit} cities. Remove one to add another.",
                    details={"limit": limit},
                )
            for item in existing:
                if (
                    round(float(item.get("latitude", 0)), 3)
                    == round(float(city["latitude"]), 3)
                    and round(float(item.get("longitude", 0)), 3)
                    == round(float(city["longitude"]), 3)
                ):
                    raise ConflictError(
                        f"{city['name']} is already in your saved cities.",
                        details={"favorite_id": item["id"]},
                    )

            reference = collection.document()
            reference.set(
                {
                    "name": city["name"],
                    "country": city.get("country", ""),
                    "admin1": city.get("admin1", ""),
                    "latitude": float(city["latitude"]),
                    "longitude": float(city["longitude"]),
                    "unit": city.get("unit", "metric"),
                    "created_at": firestore.SERVER_TIMESTAMP,
                },
                timeout=_TIMEOUT,
            )
            snapshot = reference.get(timeout=_TIMEOUT)
            return _serialize(snapshot)
        except (ConflictError, DependencyUnavailable):
            raise
        except Exception as exc:
            logger.exception("Firestore favorite write failed")
            raise DependencyUnavailable("Could not save the city to Firestore.") from exc

    def remove_favorite(self, owner_id: str, favorite_id: str) -> None:
        reference = self._collection(owner_id, "favorites").document(favorite_id)
        try:
            if not reference.get(timeout=_TIMEOUT).exists:
                raise NotFoundError("That saved city no longer exists.")
            reference.delete(timeout=_TIMEOUT)
        except NotFoundError:
            raise
        except Exception as exc:
            logger.exception("Firestore favorite delete failed")
            raise DependencyUnavailable("Could not remove the saved city.") from exc

    # --------------------------------------------------------------- history

    def record_search(self, owner_id: str, entry: dict, limit: int = 10) -> None:
        collection = self._collection(owner_id, "history")
        try:
            collection.add(
                {
                    "query": entry["query"],
                    "name": entry["name"],
                    "latitude": float(entry["latitude"]),
                    "longitude": float(entry["longitude"]),
                    "country": entry.get("country", ""),
                    "unit": entry.get("unit", "metric"),
                    "created_at": firestore.SERVER_TIMESTAMP,
                },
                timeout=_TIMEOUT,
            )
            recent = [
                doc
                for doc in collection.order_by(
                    "created_at", direction=firestore.Query.DESCENDING
                )
                .limit(200)
                .stream(timeout=_TIMEOUT)
            ]
            for stale in recent[limit:]:
                stale.reference.delete(timeout=_TIMEOUT)
        except Exception:
            # History is a convenience feature: never fail a weather request for it.
            logger.warning("Firestore history write failed", exc_info=True)

    def list_history(self, owner_id: str, limit: int = 10) -> list[dict]:
        try:
            query = (
                self._collection(owner_id, "history")
                .order_by("created_at", direction=firestore.Query.DESCENDING)
                .limit(limit)
            )
            return [_serialize(doc) for doc in query.stream(timeout=_TIMEOUT)]
        except Exception as exc:
            logger.exception("Firestore history read failed")
            raise DependencyUnavailable("Could not load recent searches from Firestore.") from exc

    # --------------------------------------------------------------- exports

    def save_export(self, owner_id: str, export_id: str, meta: dict) -> dict:
        reference = self._collection(owner_id, "exports").document(export_id)
        try:
            reference.set(
                {
                    **meta,
                    "created_at": firestore.SERVER_TIMESTAMP,
                },
                timeout=_TIMEOUT,
            )
            return _serialize(reference.get(timeout=_TIMEOUT))
        except Exception as exc:
            logger.exception("Firestore export metadata write failed")
            raise DependencyUnavailable("Could not record the export in Firestore.") from exc

    def list_exports(self, owner_id: str, limit: int = 10) -> list[dict]:
        try:
            query = (
                self._collection(owner_id, "exports")
                .order_by("created_at", direction=firestore.Query.DESCENDING)
                .limit(limit)
            )
            return [_serialize(doc) for doc in query.stream(timeout=_TIMEOUT)]
        except Exception as exc:
            logger.exception("Firestore export list failed")
            raise DependencyUnavailable("Could not load exports from Firestore.") from exc

    def get_export(self, owner_id: str, export_id: str) -> dict | None:
        try:
            snapshot = self._collection(owner_id, "exports").document(export_id).get(timeout=_TIMEOUT)
            if not snapshot.exists:
                return None
            return _serialize(snapshot)
        except Exception as exc:
            logger.exception("Firestore export read failed")
            raise DependencyUnavailable("Could not load the export from Firestore.") from exc

    def delete_export(self, owner_id: str, export_id: str) -> dict | None:
        snapshot = self.get_export(owner_id, export_id)
        if snapshot is None:
            return None
        try:
            self._collection(owner_id, "exports").document(export_id).delete(timeout=_TIMEOUT)
            return snapshot
        except Exception as exc:
            logger.exception("Firestore export delete failed")
            raise DependencyUnavailable("Could not remove the export record.") from exc

    # ----------------------------------------------------------------- health

    def ping(self) -> bool:
        try:
            next(iter(self._client.collection("owners").limit(1).stream(timeout=5.0)), None)
            return True
        except Exception:
            logger.warning("Firestore health check failed", exc_info=True)
            return False
