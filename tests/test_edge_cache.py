"""What the CDN may keep, and what it must never keep."""

import pytest


@pytest.mark.parametrize("path", ["/", "/archive", "/series", "/about", "/contact", "/api/photos", "/api/categories"])
def test_public_pages_may_be_kept(client, path):
    assert "s-maxage=60" in client.get(path).headers["Cache-Control"]


@pytest.mark.parametrize(
    "path",
    ["/admin/login", "/admin", "/contact?sent=true&email=a@example.com", "/photo/no-such-frame"],
)
def test_private_or_missing_pages_are_not(client, path):
    response = client.get(path, follow_redirects=False)
    assert "s-maxage" not in response.headers.get("Cache-Control", "")
