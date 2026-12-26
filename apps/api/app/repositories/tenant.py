"""All access to tenant-owned data goes through Repo, which always injects organization_id."""
from typing import Any, Generic, TypeVar

from beanie import PydanticObjectId
from fastapi import HTTPException

from app.core.security import now
from app.models import Tenant

T = TypeVar("T", bound=Tenant)


class Repo(Generic[T]):
    def __init__(self, model: type[T], organization_id: str):
        if not organization_id:
            raise ValueError("organization_id is required")
        self.model = model
        self.org = organization_id

    def scope(self, query: dict[str, Any] | None = None) -> dict[str, Any]:
        # organization_id is applied last so a caller-supplied query can never override it
        return {**(query or {}), "organization_id": self.org}

    def find(self, query: dict[str, Any] | None = None):
        return self.model.find(self.scope(query))

    async def find_one(self, query: dict[str, Any]) -> T | None:
        return await self.model.find_one(self.scope(query))

    async def get(self, id: str) -> T:
        item = None
        if PydanticObjectId.is_valid(id):
            item = await self.find_one({"_id": PydanticObjectId(id)})
        if item is None:
            raise HTTPException(404, f"{self.model.__name__} not found")
        return item

    async def add(self, **data: Any) -> T:
        data["organization_id"] = self.org
        return await self.model(**data).insert()

    async def update(self, item: T, **data: Any) -> T:
        assert item.organization_id == self.org
        data.pop("organization_id", None)
        for key, value in data.items():
            setattr(item, key, value)
        item.updated_at = now()
        await item.save()
        return item

    async def delete(self, id: str) -> None:
        await (await self.get(id)).delete()

    async def count(self, query: dict[str, Any] | None = None) -> int:
        return await self.find(query).count()

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
        cursor = await self.model.get_pymongo_collection().aggregate([{"$match": self.scope()}, *pipeline])
        return await cursor.to_list()
