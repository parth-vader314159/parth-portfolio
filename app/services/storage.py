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

import hashlib
import json
import mimetypes
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from base64 import b64encode
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from uuid import uuid4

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


# Which Cloudinary resource type a key belongs to. Cloudinary stores and
# serves pictures and arbitrary files down different paths, and the choice has
# to be reproducible from the key alone — `url` is called long after the
# upload, with nothing recorded but the key.
_PICTURES = {".webp", ".jpg", ".jpeg", ".png", ".gif", ".avif"}


@lru_cache(maxsize=1)
def _tls_context() -> ssl.SSLContext:
    """A TLS context that can actually verify a certificate.

    `urllib` asks OpenSSL for the system trust store, and on a python.org
    build for macOS there is nothing at the path it looks in — every HTTPS
    call fails to verify rather than failing to connect, which reads like a
    network fault and is not one. certifi carries the authorities, so use it
    where it is installed and fall back to the platform's own store (Linux
    images, where this deploys, do have one).

    Verification is never disabled: an upload carries the account's secret.
    """
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _cloudinary_kind(key: str) -> str:
    return "image" if Path(key).suffix.lower() in _PICTURES else "raw"


def _cloudinary_id(key: str, kind: str) -> str:
    """The public id for a key.

    Cloudinary appends the format to an image's id and serves it back with the
    extension on the end, so the id is the key without its suffix and the
    delivery path is the key unchanged. Raw files keep theirs.
    """
    return key[: -len(Path(key).suffix)] if kind == "image" else key


class CloudinaryStorage:
    """Cloudinary, which gives storage and a CDN away without asking for a card.

    The app has already done the image work by the time anything reaches here —
    Pillow has resized and re-encoded every derivative — so this uploads the
    finished bytes and serves them back untouched. No transformation is ever
    requested, which is what keeps the free plan's credits going on storage and
    bandwidth rather than on work already done.
    """

    API = "https://api.cloudinary.com/v1_1"
    CDN = "https://res.cloudinary.com"

    def __init__(self) -> None:
        self._cloud = settings.cloudinary_cloud_name
        self._key = settings.cloudinary_api_key
        self._secret = settings.cloudinary_api_secret

    # -- signing ---------------------------------------------------------
    def _sign(self, params: dict[str, str]) -> str:
        """Cloudinary's upload signature: the parameters, sorted, then the secret."""
        packed = "&".join(f"{k}={params[k]}" for k in sorted(params))
        return hashlib.sha1((packed + self._secret).encode()).hexdigest()

    def _auth_header(self) -> str:
        raw = f"{self._key}:{self._secret}".encode()
        return "Basic " + b64encode(raw).decode()

    # -- the Storage protocol --------------------------------------------
    def put(self, key: str, data: bytes) -> None:
        kind = _cloudinary_kind(key)
        signed = {
            # Delivery URLs here carry no version, and Cloudinary does not
            # invalidate a versionless URL whose public id contains slashes —
            # which all of ours do. Overwriting without this would leave the
            # CDN serving the old bytes.
            "invalidate": "true",
            "overwrite": "true",
            "public_id": _cloudinary_id(key, kind),
            "timestamp": str(int(time.time())),
        }
        fields = dict(signed, api_key=self._key, signature=self._sign(signed))

        boundary = uuid4().hex
        body = bytearray()
        for name, value in fields.items():
            body += (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode()
        body += (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{Path(key).name}"\r\n'
            f"Content-Type: {mimetypes.guess_type(key)[0] or 'application/octet-stream'}"
            "\r\n\r\n"
        ).encode()
        body += data
        body += f"\r\n--{boundary}--\r\n".encode()

        request = urllib.request.Request(
            f"{self.API}/{self._cloud}/{kind}/upload",
            data=bytes(body),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60, context=_tls_context()) as response:
                json.load(response)
        except urllib.error.HTTPError as exc:  # surface Cloudinary's own reason
            raise RuntimeError(
                f"Cloudinary rejected {key}: {exc.code} {exc.read()[:300].decode(errors='replace')}"
            ) from exc

    def delete_prefix(self, prefix: str) -> None:
        """Delete every object under a prefix, both kinds.

        A photograph's derivatives are all pictures and its original may not
        be, and the caller knows only the prefix — so ask about both rather
        than guess.
        """
        for kind in ("image", "raw"):
            query = urllib.parse.urlencode({"prefix": prefix})
            request = urllib.request.Request(
                f"{self.API}/{self._cloud}/resources/{kind}/upload?{query}",
                headers={"Authorization": self._auth_header()},
                method="DELETE",
            )
            try:
                with urllib.request.urlopen(request, timeout=30, context=_tls_context()) as response:
                    response.read()
            except urllib.error.HTTPError as exc:
                # 404 simply means nothing of that kind is stored here.
                if exc.code != 404:
                    raise

    def url(self, key: str) -> str:
        return f"{self.CDN}/{self._cloud}/{_cloudinary_kind(key)}/upload/{key}"


@lru_cache
def get_storage() -> Storage:
    """The configured backend: Cloudinary, a bucket, or the local disk."""
    if settings.cloudinary_cloud_name:
        return CloudinaryStorage()
    if settings.s3_bucket:
        return S3Storage()
    return LocalStorage()


def using_bucket() -> bool:
    """True when media is held off the app, so the app need not serve it."""
    return settings.media_in_bucket
