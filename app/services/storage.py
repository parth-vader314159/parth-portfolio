"""Where photographs live: the local disk in development, a bucket in production.

Nothing else in the app touches a path or a bucket. Callers hand this module a
key — "derived/a1b2c3-1024.webp" — with the bytes to store under it, and ask
for the URL to serve it from. Which backend answers is a matter of
configuration: set S3_BUCKET and uploads go to object storage, leave it unset
and they go under MEDIA_DIR exactly as before.

This exists because free hosting has no persistent disk. A free web service
rebuilds its filesystem on every deploy, so a photograph written beside the
code is gone the next time the site ships. The bucket outlives the service.
"""
from __future__ import annotations

import mimetypes
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.config import settings

# A year, immutable: every key carries a random stem, so a given key's bytes
# never change. Only reached in bucket mode; the local mount sets its own.
CACHE_CONTROL = "public, max-age=31536000, immutable"


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def delete_prefix(self, prefix: str) -> None: ...
    def url(self, key: str) -> str: ...


class LocalStorage:
    """Files under MEDIA_DIR, served by the app's own /media mount."""

    def put(self, key: str, data: bytes) -> None:
        path = settings.media_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def delete_prefix(self, prefix: str) -> None:
        target = settings.media_dir / prefix
        if not target.parent.is_dir():
            return
        for path in target.parent.glob(f"{target.name}*"):
            path.unlink(missing_ok=True)

    def url(self, key: str) -> str:
        return f"/media/{key}"


class S3Storage:
    """An S3-compatible bucket — Cloudflare R2, Backblaze B2, AWS S3.

    Reads are not proxied through the app: `url` points straight at the
    bucket's public hostname, so photographs are served even while a sleeping
    free web service is waking up, and they never cost the service bandwidth.
    """

    def __init__(self) -> None:
        import boto3
        from botocore.config import Config

        self._bucket = settings.s3_bucket
        self._public = settings.s3_public_base_url.rstrip("/")

        # boto3 1.36 began sending streaming CRC32 checksums on every upload,
        # which some S3-compatible stores reject outright. Ask for them only
        # where the API actually requires them — and tolerate an older
        # botocore that has never heard of the option.
        options = {"signature_version": "s3v4"}
        try:
            config = Config(
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                **options,
            )
        except TypeError:  # botocore < 1.36
            config = Config(**options)

        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            aws_access_key_id=settings.s3_access_key_id or None,
            aws_secret_access_key=settings.s3_secret_access_key or None,
            region_name=settings.s3_region,
            config=config,
        )

    def put(self, key: str, data: bytes) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=mimetypes.guess_type(key)[0] or "application/octet-stream",
            CacheControl=CACHE_CONTROL,
        )

    def delete_prefix(self, prefix: str) -> None:
        pages = self._client.get_paginator("list_objects_v2").paginate(
            Bucket=self._bucket, Prefix=prefix
        )
        for page in pages:
            keys = [{"Key": obj["Key"]} for obj in page.get("Contents", ())]
            if keys:
                self._client.delete_objects(
                    Bucket=self._bucket, Delete={"Objects": keys}
                )

    def url(self, key: str) -> str:
        return f"{self._public}/{key}"


@lru_cache
def get_storage() -> Storage:
    """The configured backend. A bucket if one is named, the disk otherwise."""
    if settings.s3_bucket:
        return S3Storage()
    return LocalStorage()


def using_bucket() -> bool:
    """True when media is in object storage, so the app need not serve it."""
    return bool(settings.s3_bucket)
