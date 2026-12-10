"""The Cloudinary backend's two halves that cannot be checked in production.

A wrong signature or a wrong key-to-URL mapping fails only once photographs
are live, and fails opaquely — a 401 from an API, or an <img> that resolves to
nothing. Both are pure functions of the key and the secret, so both are pinned
here instead.
"""
from __future__ import annotations

import pytest

from app.services import storage as st


@pytest.fixture
def cloudinary(monkeypatch):
    for name, value in (
        ("cloudinary_cloud_name", "demo"),
        ("cloudinary_api_key", "123"),
        ("cloudinary_api_secret", "abcd"),
    ):
        monkeypatch.setattr(st.settings, name, value, raising=False)
    return st.CloudinaryStorage()


# The two worked examples in Cloudinary's authentication_signatures docs.
@pytest.mark.parametrize(
    "params, expected",
    [
        ({"timestamp": "1315060510"}, "a21ad0f63beb4de2e5575204b79ab90bffb02c10"),
        (
            {
                "eager": "w_400,h_300,c_pad|w_260,h_200,c_crop",
                "public_id": "sample_image",
                "timestamp": "1315060510",
            },
            "bfd09f95f331f558cbd1320e67aa8d488770583e",
        ),
    ],
)
def test_signature_matches_cloudinarys_documented_vectors(cloudinary, params, expected):
    assert cloudinary._sign(params) == expected


@pytest.mark.parametrize(
    "key, kind, public_id",
    [
        # Pictures: the format is appended on delivery, so the id drops it.
        ("derived/a1b2c3-1024.webp", "image", "derived/a1b2c3-1024"),
        ("originals/a1b2c3.jpg", "image", "originals/a1b2c3"),
        ("originals/a1b2c3.JPEG", "image", "originals/a1b2c3"),
        # Anything else is raw, and raw keeps its extension in the id.
        ("originals/a1b2c3.tif", "raw", "originals/a1b2c3.tif"),
    ],
)
def test_key_maps_to_the_right_resource_type_and_id(key, kind, public_id):
    assert st._cloudinary_kind(key) == kind
    assert st._cloudinary_id(key, kind) == public_id


@pytest.mark.parametrize(
    "key",
    ["derived/a1b2c3-1024.webp", "originals/a1b2c3.jpg", "originals/a1b2c3.tif"],
)
def test_delivery_url_is_the_key_unchanged(cloudinary, key):
    """Whatever the resource type, the key survives the round trip verbatim."""
    assert cloudinary.url(key).endswith(f"/upload/{key}")
    assert cloudinary.url(key).startswith("https://res.cloudinary.com/demo/")


def test_cloudinary_wins_over_a_bucket_and_the_disk(cloudinary, monkeypatch):
    monkeypatch.setattr(st.settings, "s3_bucket", "also-set", raising=False)
    st.get_storage.cache_clear()
    try:
        assert isinstance(st.get_storage(), st.CloudinaryStorage)
    finally:
        st.get_storage.cache_clear()


def test_the_disk_is_used_when_nothing_is_configured(monkeypatch):
    monkeypatch.setattr(st.settings, "cloudinary_cloud_name", "", raising=False)
    monkeypatch.setattr(st.settings, "s3_bucket", "", raising=False)
    st.get_storage.cache_clear()
    try:
        assert isinstance(st.get_storage(), st.LocalStorage)
    finally:
        st.get_storage.cache_clear()
