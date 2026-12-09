"""Export serialisation and Cloud Storage access."""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from datetime import UTC, datetime

from google.cloud import storage

from ..errors import DependencyUnavailable

logger = logging.getLogger(__name__)

_CONTENT_TYPES = {"json": "application/json", "csv": "text/csv"}


def _slug(text: str, fallback: str = "location") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return cleaned[:40] or fallback


def filename_for(payload: dict, export_format: str) -> str:
    city = _slug(payload.get("location", {}).get("name", ""))
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    return f"weather-{city}-{stamp}.{export_format}"


def serialize_export(payload: dict, export_format: str) -> tuple[bytes, str]:
    """Return (body, content_type) for a forecast snapshot."""
    if export_format == "json":
        document = {
            "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": "Open-Meteo",
            "location": payload.get("location"),
            "unit": payload.get("unit"),
            "units": payload.get("units"),
            "current": payload.get("current"),
            "daily": payload.get("daily"),
            "hourly": payload.get("hourly"),
        }
        return json.dumps(document, indent=2, ensure_ascii=False).encode("utf-8"), "application/json"

    if export_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "date",
                "description",
                "temp_max",
                "temp_min",
                "precipitation_sum",
                "precipitation_probability",
                "uv_index",
                "sunrise",
                "sunset",
                "wind_max",
            ]
        )
        for day in payload.get("daily", []):
            writer.writerow(
                [
                    day.get("date"),
                    day.get("description"),
                    day.get("temp_max"),
                    day.get("temp_min"),
                    day.get("precipitation_sum"),
                    day.get("precipitation_probability"),
                    day.get("uv_index"),
                    day.get("sunrise"),
                    day.get("sunset"),
                    day.get("wind_max"),
                ]
            )
        return buffer.getvalue().encode("utf-8"), "text/csv"

    raise ValueError(f"Unsupported export format: {export_format}")


class ExportStorage:
    """Cloud Storage adapter for forecast exports."""

    def __init__(self, bucket_name: str, *, project: str | None = None) -> None:
        self.bucket_name = bucket_name
        self._client = storage.Client(project=project)
        self._bucket = self._client.bucket(bucket_name)

    @property
    def content_types(self) -> dict:
        return dict(_CONTENT_TYPES)

    def upload(self, blob_name: str, body: bytes, content_type: str) -> None:
        try:
            blob = self._bucket.blob(blob_name)
            blob.upload_from_string(body, content_type=content_type)
        except Exception as exc:
            logger.exception("Cloud Storage upload failed for %s", blob_name)
            raise DependencyUnavailable("Could not save the export to Cloud Storage.") from exc

    def download(self, blob_name: str) -> bytes:
        try:
            return self._bucket.blob(blob_name).download_as_bytes()
        except Exception as exc:
            logger.exception("Cloud Storage download failed for %s", blob_name)
            raise DependencyUnavailable("Could not read the export from Cloud Storage.") from exc

    def delete(self, blob_name: str) -> None:
        try:
            blob = self._bucket.blob(blob_name)
            if blob.exists():
                blob.delete()
        except Exception as exc:
            logger.exception("Cloud Storage delete failed for %s", blob_name)
            raise DependencyUnavailable("Could not remove the export from Cloud Storage.") from exc

    def ping(self) -> bool:
        """Check the permission the app actually needs: object listing.

        Bucket.exists() performs a storage.buckets.get metadata call, which the
        runtime service account intentionally does not have (it only holds
        object permissions). Listing one object verifies the same credentials
        the export routes use without requiring extra IAM.
        """
        try:
            next(iter(self._bucket.list_blobs(max_results=1, timeout=5.0)), None)
            return True
        except Exception:
            logger.warning("Cloud Storage health check failed", exc_info=True)
            return False

    def blob_path(self, owner_id: str, export_id: str, filename: str) -> str:
        return f"exports/{owner_id}/{export_id}-{filename}"
