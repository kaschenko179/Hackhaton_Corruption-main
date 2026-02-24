from typing import Any
from pymongo import MongoClient
from pymongo.collection import Collection
from .config import settings


class MongoDB:
    def __init__(self) -> None:
        self.client: MongoClient | None = None
        self.db = None

    def connect(self) -> None:
        self.client = MongoClient(settings.MONGO_URI)
        self.db = self.client[settings.MONGO_DB_NAME]

    def close(self) -> None:
        if self.client:
            self.client.close()

    @property
    def candidates(self) -> Collection[dict[str, Any]]:
        return self.db["candidates"]

    @property
    def candidates_search(self) -> Collection[dict[str, Any]]:
        return self.db["candidates_search"]

    @property
    def candidates_find(self) -> Collection[dict[str, Any]]:
        return self.db["candidates_find"]


mongo = MongoDB()
