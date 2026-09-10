"""The contact form — both the JSON path and the no-JavaScript POST."""
from __future__ import annotations

from sqlalchemy import func, select

from app.models import Inquiry
from app.services.inquiries import RATE_LIMIT_MAX

GOOD = {
    "name": "Ravi Kumar",
    "email": "ravi@example.com",
    "shoot_type": "automotive",
    "brief": "Track day at BIC in March, need paddock and on-track coverage.",
}


def _count(db) -> int:
    return db.scalar(select(func.count()).select_from(Inquiry)) or 0


# --- JSON path -------------------------------------------------------------


def test_valid_inquiry_is_stored(client, db):
    response = client.post("/api/inquiries", json=GOOD)
    assert response.status_code == 201
    assert response.json()["ok"] is True
    assert _count(db) == 1


def test_response_does_not_echo_stored_row(client):
    body = client.post("/api/inquiries", json=GOOD).json()
    assert "id" not in body and "email" not in body


def test_missing_fields_rejected(client, db):
    assert client.post("/api/inquiries", json={}).status_code == 422
    assert _count(db) == 0


def test_bad_email_rejected(client, db):
    assert client.post("/api/inquiries", json={**GOOD, "email": "nope"}).status_code == 422
    assert _count(db) == 0


def test_short_brief_rejected(client, db):
    assert client.post("/api/inquiries", json={**GOOD, "brief": "hi"}).status_code == 422
    assert _count(db) == 0


def test_invalid_shoot_type_rejected(client, db):
    assert client.post("/api/inquiries", json={**GOOD, "shoot_type": "wedding"}).status_code == 422
    assert _count(db) == 0


def test_honeypot_looks_successful_but_stores_nothing(client, db):
    response = client.post("/api/inquiries", json={**GOOD, "website": "http://spam.example"})
    assert response.status_code == 201
    assert _count(db) == 0


def test_rate_limited_after_repeated_sends(client, db):
    for _ in range(RATE_LIMIT_MAX):
        assert client.post("/api/inquiries", json=GOOD).status_code == 201
    blocked = client.post("/api/inquiries", json=GOOD)
    assert blocked.status_code == 429
    assert _count(db) == RATE_LIMIT_MAX


# --- HTML form path (JavaScript disabled) ----------------------------------


def test_form_post_redirects_on_success(client, db):
    response = client.post("/contact", data=GOOD, follow_redirects=False)
    assert response.status_code == 303
    assert "sent=1" in response.headers["location"]
    assert _count(db) == 1


def test_form_post_rerenders_with_errors(client, db):
    response = client.post(
        "/contact", data={**GOOD, "email": "broken"}, follow_redirects=False
    )
    assert response.status_code == 422
    assert "That email address doesn&#39;t look right." in response.text
    # The other fields survive the round trip.
    assert "Ravi Kumar" in response.text
    assert _count(db) == 0


def test_form_post_honeypot_silently_dropped(client, db):
    response = client.post(
        "/contact", data={**GOOD, "website": "spam"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert _count(db) == 0


def test_success_banner_shown_after_redirect(client):
    body = client.get("/contact?sent=1&email=ravi@example.com").text
    assert "Brief received." in body
    assert "ravi@example.com" in body
