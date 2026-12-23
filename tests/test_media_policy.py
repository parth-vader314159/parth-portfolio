"""Whatever origin photographs are linked from, the page must allow it."""

import pytest

from app import main
from app.config import Settings
from app.services import storage


def test_no_extra_origin_when_the_app_serves_its_own(client):
    policy = client.get("/").headers["Content-Security-Policy"]
    assert "img-src 'self' data: blob:;" in policy


@pytest.mark.parametrize(
    ("backend", "values"),
    [
        (storage.CloudinaryStorage, {"cloudinary_cloud_name": "demo"}),
        (
            storage.S3Storage,
            {
                "s3_bucket": "b",
                "s3_region": "auto",
                "s3_endpoint_url": "https://s3.example.com",
                "s3_public_base_url": "https://media.example.com",
            },
        ),
    ],
)
def test_policy_covers_the_links_storage_hands_out(client, monkeypatch, backend, values):
    off = {"cloudinary_cloud_name": "", "s3_bucket": "", "s3_public_base_url": ""}
    settings = Settings(**{**off, **values})
    monkeypatch.setattr(storage, "settings", settings)
    monkeypatch.setattr(main, "_IMG_SOURCES", ("'self'", settings.media_source))

    policy = client.get("/").headers["Content-Security-Policy"]
    allowed = policy.split("img-src ")[1].split(";")[0].split()
    link = backend().url("derived/abc-640.webp")
    assert any(link.startswith(source) for source in allowed)
