"""Email about enquiries, sent through an ordinary mailbox.

Gmail over SMTP: free, no card, and the sender is an address the visitor can
actually reply to. With no password configured nothing is sent and nothing
breaks — the enquiry is in the database either way.
"""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

import certifi

from app.config import settings
from app.models import Inquiry

logger = logging.getLogger(__name__)

TIMEOUT = 10  # seconds; somebody is watching a button say "Sending…"
OWNER = "Parth Sharma"


def configured() -> bool:
    return bool(settings.mail_username and settings.mail_password)


def _message(to: str, subject: str, body: str, reply_to: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((OWNER, settings.mail_username))
    msg["To"] = to
    msg["Reply-To"] = reply_to
    # A header is one line. The name in it was typed by a stranger.
    msg["Subject"] = re.sub(r"\s+", " ", subject)[:180]
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=settings.mail_username.partition("@")[2] or None)
    # Tells other people's out-of-office replies not to answer this.
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(body)
    return msg


def notice(inquiry: Inquiry) -> EmailMessage:
    """To Parth: who, what, and a Reply button that answers them directly."""
    admin = settings.base_url.rstrip("/") + "/admin/inquiries"
    return _message(
        settings.notify_email or settings.contact_email,
        f"New enquiry: {inquiry.name} ({inquiry.shoot_type.label})",
        f"{inquiry.name} sent a message through the website.\n\n"
        f"Email: {inquiry.email}\n"
        f"Type of shoot: {inquiry.shoot_type.label}\n\n"
        f"{inquiry.brief}\n\n"
        "--\n"
        "Reply to this email and it goes straight to them.\n"
        f"All enquiries: {admin}\n",
        reply_to=inquiry.email,
    )


def _greeting(name: str) -> str:
    """Their first name, if that is what it is.

    Anyone can type anyone's address into the form, so nothing they wrote is
    passed on: no brief, and no "name" that is really a link or an advert.
    """
    first = name.split()[0] if name.split() else ""
    ok = len(first) <= 24 and all(c.isalpha() or c in "'’-" for c in first)
    return f"Hi {first}," if first and ok else "Hi,"


def confirmation(inquiry: Inquiry) -> EmailMessage:
    """To the sender: it arrived, and when to expect an answer."""
    return _message(
        inquiry.email,
        "Got your message",
        f"{_greeting(inquiry.name)}\n\n"
        "Thanks for getting in touch. Your message has reached me, and I'll "
        "reply within two days.\n\n"
        "If you want to add anything, a date, a place or a reference picture, "
        "just reply to this email.\n\n"
        f"{OWNER}\n"
        f"{settings.base_url.rstrip('/')}\n\n"
        "--\n"
        "You're getting this because this address was entered in the contact "
        "form on my site. If that wasn't you, you can ignore it.\n",
        reply_to=settings.contact_email,
    )


def _connect() -> smtplib.SMTP:
    tls = ssl.create_default_context(cafile=certifi.where())
    if settings.mail_port == 465:
        return smtplib.SMTP_SSL(settings.mail_host, 465, timeout=TIMEOUT, context=tls)
    server = smtplib.SMTP(settings.mail_host, settings.mail_port, timeout=TIMEOUT)
    server.starttls(context=tls)
    return server


def announce(inquiry: Inquiry, *, confirm: bool) -> tuple[bool, bool]:
    """Tell Parth, and the sender if `confirm`. Returns (told, confirmed).

    Never raises: the enquiry is already stored, and a mail server having a bad
    day, or an address no server will take, is not the visitor's problem.
    """
    told = confirmed = False
    if not configured():
        return told, confirmed
    try:
        with _connect() as server:
            server.login(settings.mail_username, settings.mail_password)
            try:
                server.send_message(notice(inquiry))
                told = True
            except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
                logger.exception("The notice of inquiry %s was refused", inquiry.id)
            if confirm:
                server.send_message(confirmation(inquiry))
                confirmed = True
    except Exception:
        logger.exception("Mail about inquiry %s stopped part-way", inquiry.id)
    return told, confirmed
