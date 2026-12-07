from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError
from strawberry.fastapi import BaseContext
import strawberry

from app.config import Settings


class DatabaseManager:
    """Administra la conexión asíncrona única hacia MongoDB."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: AsyncMongoClient[dict[str, Any]] | None = None

    def connect(self) -> None:
        if self._client is None:
            self._client = AsyncMongoClient(
                self._settings.mongo_uri,
                serverSelectionTimeoutMS=self._settings.server_selection_timeout_ms,
                tz_aware=True,
            )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    @property
    def client(self) -> AsyncMongoClient[dict[str, Any]]:
        if self._client is None:
            self.connect()
        assert self._client is not None
        return self._client

    @property
    def db(self) -> AsyncDatabase[dict[str, Any]]:
        return self.client[self._settings.mongo_db]

    @property
    def movies(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["movies"]

    @property
    def reviews(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["reviews"]

    @property
    def users(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["users"]

    @property
    def audit_logs(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["audit_logs"]

    @property
    def system_state(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["system_state"]

    @property
    def translations(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["translations"]

    @property
    def movies_quarantine(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["movies_quarantine"]

    async def ping(self) -> bool:
        try:
            res = await self.client.admin.command("ping")
            return bool(res.get("ok"))
        except PyMongoError:
            return False


class GraphQLContext(BaseContext):
    def __init__(self, db_manager: DatabaseManager, settings: Settings) -> None:
        super().__init__()
        self.db_manager = db_manager
        self.settings = settings


def get_db(info: strawberry.Info[GraphQLContext, Any]) -> DatabaseManager:
    return info.context.db_manager


def get_settings_from_info(info: strawberry.Info[GraphQLContext, Any]) -> Settings:
    return info.context.settings
