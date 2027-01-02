import hashlib
from pathlib import Path

import dns.asyncresolver
import dns.resolver
import redis.asyncio as redis
from beanie import init_beanie
from pymongo import AsyncMongoClient, MongoClient

from app import models
from app.core.config import get_settings
from app.models import DOCUMENTS

_client: AsyncMongoClient | None = None
_sync_client: MongoClient | None = None
_redis: redis.Redis | None = None


def _configure_dns() -> None:
    servers = [x.strip() for x in get_settings().mongodb_dns_servers.split(",") if x.strip()]
    if servers:
        for module in (dns.resolver, dns.asyncresolver):
            resolver = module.Resolver(configure=False)
            resolver.nameservers = servers
            module.default_resolver = resolver


async def connect_db() -> None:
    global _client, _redis
    s = get_settings()
    _configure_dns()
    _client = AsyncMongoClient(s.mongodb_uri, tz_aware=True, serverSelectionTimeoutMS=8000)
    # Creating indexes takes many round trips and slows every cold start, so it only
    # runs again after the models (or the rate limit storage) have changed.
    signature = hashlib.sha256(Path(models.__file__).read_bytes() + str(bool(s.redis_url)).encode()).hexdigest()
    current = await get_db().meta.find_one({"_id": "indexes"})
    indexed = bool(current) and current["signature"] == signature
    await init_beanie(database=get_db(), document_models=DOCUMENTS, skip_indexes=indexed)
    if s.redis_url:
        _redis = redis.from_url(s.redis_url, decode_responses=True)
    if not indexed:
        if not s.redis_url:
            await get_db().rate_limits.create_index("expires_at", expireAfterSeconds=0)
        await get_db().meta.update_one({"_id": "indexes"}, {"$set": {"signature": signature}}, upsert=True)


def get_db():
    assert _client is not None
    return _client[get_settings().mongodb_db]


async def close_db() -> None:
    global _sync_client
    if _client:
        await _client.close()
    if _sync_client:
        _sync_client.close()
        _sync_client = None
    if _redis:
        await _redis.aclose()


def sync_mongo() -> MongoClient:
    """Sync client used only by the LangGraph checkpointer."""
    global _sync_client
    if _sync_client is None:
        _configure_dns()
        _sync_client = MongoClient(get_settings().mongodb_uri, tz_aware=True)
    return _sync_client


def get_redis() -> redis.Redis:
    assert _redis is not None
    return _redis


async def ping() -> None:
    assert _client is not None
    await _client.admin.command("ping")
    if _redis:
        await _redis.ping()
