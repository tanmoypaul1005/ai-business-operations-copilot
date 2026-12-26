"""Object storage for original uploads: local volume, any S3-compatible service or Cloudinary."""
import asyncio
from functools import lru_cache
from pathlib import Path

import boto3
import cloudinary.uploader
import cloudinary.utils
import httpx

from app.core.config import get_settings


@lru_cache
def _s3():
    s = get_settings()
    return boto3.client(
        "s3", endpoint_url=s.s3_endpoint_url or None, region_name=s.s3_region or None,
        aws_access_key_id=s.s3_access_key_id or None, aws_secret_access_key=s.s3_secret_access_key or None)


def _cloudinary() -> dict:
    s = get_settings()
    return {"cloud_name": s.cloudinary_cloud_name, "api_key": s.cloudinary_api_key,
            "api_secret": s.cloudinary_api_secret}


# "authenticated" keeps company documents from being readable by URL alone
_ASSET = {"resource_type": "raw", "type": "authenticated"}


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
    elif s.storage_backend == "cloudinary":
        cloudinary.uploader.upload(data, public_id=key, **_ASSET, **_cloudinary())
    else:
        path = _local(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _get(key: str) -> bytes:
    s = get_settings()
    if s.storage_backend == "s3":
        return _s3().get_object(Bucket=s.s3_bucket, Key=key)["Body"].read()
    if s.storage_backend == "cloudinary":
        url = cloudinary.utils.private_download_url(key, "", **_ASSET, **_cloudinary())
        response = httpx.get(url, timeout=60, follow_redirects=True)
        response.raise_for_status()
        return response.content
    return _local(key).read_bytes()


def _delete(key: str) -> None:
    s = get_settings()
    if s.storage_backend == "s3":
        _s3().delete_object(Bucket=s.s3_bucket, Key=key)
    elif s.storage_backend == "cloudinary":
        cloudinary.uploader.destroy(key, invalidate=True, **_ASSET, **_cloudinary())
    else:
        _local(key).unlink(missing_ok=True)


async def put(key: str, data: bytes) -> None:
    await asyncio.to_thread(_put, key, data)


async def get(key: str) -> bytes:
    return await asyncio.to_thread(_get, key)


async def delete(key: str) -> None:
    await asyncio.to_thread(_delete, key)
