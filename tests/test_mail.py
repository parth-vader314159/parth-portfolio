"""Email about enquiries. Nothing here reaches a real server."""
from __future__ import annotations

import smtplib

import pytest

from app.config import Settings, settings
from app.services import inquiries, mailer
from tests.test_inquiries import GOOD, _count


@pytest.fixture
def outbox(monkeypatch):
    monkeypatch.setattr(settings, "mail_username", "studio@example.com")
    monkeypatch.setattr(settings, "mail_password", "secret")
    monkeypatch.setattr(settings, "contact_email", "parth@example.com")
    monkeypatch.setattr(settings, "display_email", "hello@example.com")
    monkeypatch.setattr(settings, "notify_email", "")
    sent = []

    class Server:
        refuse: set[str] = set()

        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def login(self, user, password): assert (user, password) == ("studio@example.com", "secret")

        def send_message(self, message):
            if message["To"] in self.refuse:
                raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"no")})
            bytes(message)  # must survive being written to the wire
            sent.append(message)

    monkeypatch.setattr(smtplib, "SMTP_SSL", Server)
    sent_server = Server
    yield sent, sent_server
    Server.refuse = set()


def test_both_sides_hear_about_a_brief(client, outbox):
    sent, _ = outbox
    body = client.post("/api/inquiries", json=GOOD).json()
    assert body["confirmed"] is True
    notice, confirmation = sent
    assert notice["To"] == "parth@example.com" and notice["Reply-To"] == GOOD["email"]
    assert "Ravi Kumar" in notice["Subject"] and GOOD["brief"] in notice.get_content()
    assert confirmation["To"] == GOOD["email"] and confirmation["Reply-To"] == "hello@example.com"
    assert "Hi Ravi," in confirmation.get_content()


def test_plain_form_sends_them_too(client, outbox):
    response = client.post("/contact", data=GOOD, follow_redirects=False)
    assert "confirmed=1" in response.headers["location"]
    assert len(outbox[0]) == 2
    assert "A confirmation is on its way" in client.get(response.headers["location"]).text


def test_strangers_words_are_not_passed_on(client, outbox):
    client.post("/api/inquiries", json={**GOOD, "name": "WIN-CASH http://spam.example", "brief": "Visit spam.example today"})
    client.post("/api/inquiries", json={**GOOD, "name": "http://spam.example x", "email": "b@example.com"})
    for message in outbox[0]:
        if message["To"] != "parth@example.com":
            assert "spam.example" not in message.as_string()


def test_a_name_cannot_add_a_header(client, outbox):
    client.post("/api/inquiries", json={**GOOD, "name": "Eve\r\nBcc: all@example.com"})
    assert len(outbox[0]) == 2 and all(m["Bcc"] is None for m in outbox[0])


def test_one_address_is_confirmed_only_so_often(client, outbox):
    replies = [client.post("/api/inquiries", json=GOOD).json()["confirmed"] for _ in range(4)]
    assert replies == [True, True, False, False]
    assert [m["To"] for m in outbox[0]].count("parth@example.com") == 4


def test_a_flood_stops_the_mail_but_not_the_form(client, db, outbox, monkeypatch):
    monkeypatch.setattr(inquiries, "MAILED_PER_DAY", 1)
    client.post("/api/inquiries", json=GOOD)
    assert client.post("/api/inquiries", json=GOOD).json()["confirmed"] is False
    assert len(outbox[0]) == 2 and _count(db) == 2


def test_honeypot_mails_nobody_and_looks_the_same(client, outbox):
    body = client.post("/api/inquiries", json={**GOOD, "website": "x"}).json()
    assert body["confirmed"] is True and outbox[0] == []


def test_a_refused_notice_does_not_stop_the_confirmation(client, outbox):
    outbox[1].refuse = {"parth@example.com"}
    assert client.post("/api/inquiries", json=GOOD).json()["confirmed"] is True


def test_a_brief_is_kept_when_mail_is_down(client, db, outbox, monkeypatch):
    def down(*args, **kwargs):
        raise OSError("unreachable")

    monkeypatch.setattr(smtplib, "SMTP_SSL", down)
    response = client.post("/api/inquiries", json=GOOD)
    assert response.status_code == 201 and response.json()["confirmed"] is False
    assert _count(db) == 1


def test_an_unusual_address_never_breaks_the_form(client, db, outbox):
    assert client.post("/api/inquiries", json={**GOOD, "email": "पार्थ@example.com"}).status_code == 201
    assert _count(db) == 1


def test_no_password_means_no_mail(client):
    assert client.post("/api/inquiries", json=GOOD).json()["confirmed"] is False


@pytest.mark.parametrize("name,greeting", [("Ravi Kumar", "Hi Ravi,"), ("D'Souza", "Hi D'Souza,"), ("www.x.com", "Hi,"), ("A" * 40, "Hi,")])
def test_greeting(name, greeting):
    assert mailer._greeting(name) == greeting


def test_app_password_may_be_pasted_with_its_spaces():
    assert Settings(mail_password="abcd efgh ijkl mnop").mail_password == "abcdefghijklmnop"
