"""Object storage for original uploads: local volume or any S3-compatible service."""
import asyncio
from functools import lru_cache
from pathlib import Path

import boto3

from app.core.config import get_settings


@lru_cache
def _s3():
    s = get_settings()
    return boto3.client(
        "s3", endpoint_url=s.s3_endpoint_url or None, region_name=s.s3_region or None,
        aws_access_key_id=s.s3_access_key_id or None, aws_secret_access_key=s.s3_secret_access_key or None)


def _local(key: str) -> Path:
    root = Path(get_settings().storage_path).resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError("Invalid storage key")
    return path


def _put(key: str, data: bytes) -> None:
    s = get_settings()
    if s.storage_backend == "s3":
        _s3().put_object(Bucket=s.s3_bucket, Key=key, Body=data)
    else:
        path = _local(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _get(key: str) -> bytes:
    s = get_settings()
    if s.storage_backend == "s3":
        return _s3().get_object(Bucket=s.s3_bucket, Key=key)["Body"].read()
    return _local(key).read_bytes()


def _delete(key: str) -> None:
    s = get_settings()
    if s.storage_backend == "s3":
        _s3().delete_object(Bucket=s.s3_bucket, Key=key)
    else:
        _local(key).unlink(missing_ok=True)


async def put(key: str, data: bytes) -> None:
    await asyncio.to_thread(_put, key, data)


async def get(key: str) -> bytes:
    return await asyncio.to_thread(_get, key)


async def delete(key: str) -> None:
    await asyncio.to_thread(_delete, key)
