"""Repository contract shared by the API layer and tests."""

from __future__ import annotations

from abc import ABC, abstractmethod


class CityRepository(ABC):
    """Persistence for favourites, search history and export metadata."""

    @abstractmethod
    def list_favorites(self, owner_id: str, limit: int) -> list[dict]: ...

    @abstractmethod
    def add_favorite(self, owner_id: str, city: dict, limit: int) -> dict: ...

    @abstractmethod
    def remove_favorite(self, owner_id: str, favorite_id: str) -> None: ...

    @abstractmethod
    def record_search(self, owner_id: str, entry: dict, limit: int) -> None: ...

    @abstractmethod
    def list_history(self, owner_id: str, limit: int) -> list[dict]: ...

    @abstractmethod
    def save_export(self, owner_id: str, export_id: str, meta: dict) -> dict: ...

    @abstractmethod
    def list_exports(self, owner_id: str, limit: int) -> list[dict]: ...

    @abstractmethod
    def get_export(self, owner_id: str, export_id: str) -> dict | None: ...

    @abstractmethod
    def delete_export(self, owner_id: str, export_id: str) -> dict | None: ...

    @abstractmethod
    def ping(self) -> bool: ...
