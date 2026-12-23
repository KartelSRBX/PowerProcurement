"""Real sending: what is refused, how the connection is made, and what goes out."""

import smtplib

import pytest

from app.config import Settings
from app.mail.sender import (
    Attachment,
    MailSender,
    OutboundMail,
    SendFailed,
    SendRefused,
    address_of,
    config_problem,
    recipient_allowed,
)

REAL = {
    "mail_real_send_enabled": True,
    "smtp_host": "smtp.firma.rs",
    "smtp_port": 587,
    "smtp_security": "starttls",
    "smtp_user": "nabavka@firma.rs",
    "smtp_password": "secret",
    "mail_from": "Nabavka <nabavka@firma.rs>",
    "mail_allowed_recipients": "*",
}


def real(**over):
    return Settings(_env_file=None, **(REAL | over))


def mail(to="kupac@example.com", **over):
    return OutboundMail(to=to, subject="Ponuda č", body="Poštovani", approved_by="Nikita", **over)


@pytest.fixture
def server(monkeypatch):
    """Records what the app does with the mail server, for both ways of connecting."""
    log = {"calls": [], "msg": None, "fail": None}

    class Fake:
        kind = "plain"

        def __init__(self, host, port, timeout, context=None):
            log["calls"].append((self.kind, host, port))
            if isinstance(log["fail"], OSError) and not isinstance(log["fail"], smtplib.SMTPException):
                raise log["fail"]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context):
            assert context.check_hostname and context.verify_mode.name == "CERT_REQUIRED"
            log["calls"].append("starttls")

        def login(self, user, password):
            log["calls"].append(("login", user))
            if isinstance(log["fail"], smtplib.SMTPAuthenticationError):
                raise log["fail"]

        def send_message(self, msg, from_addr, to_addrs):
            if log["fail"]:
                raise log["fail"]
            log["msg"], log["envelope"] = msg, (from_addr, to_addrs)

    class FakeSSL(Fake):
        kind = "ssl"

    monkeypatch.setattr("app.mail.sender.smtplib.SMTP", Fake)
    monkeypatch.setattr("app.mail.sender.smtplib.SMTP_SSL", FakeSSL)
    return log


def test_starttls_comes_before_the_password(server):
    assert MailSender(real(mail_reply_to="prodaja@firma.rs")).send(mail()) == "smtp"
    assert server["calls"] == [("plain", "smtp.firma.rs", 587), "starttls", ("login", "nabavka@firma.rs")]
    msg = server["msg"]
    assert server["envelope"] == ("nabavka@firma.rs", ["kupac@example.com"])
    assert msg["Reply-To"] == "prodaja@firma.rs" and msg["Date"] and msg["Message-ID"].endswith("@firma.rs>")
    assert msg["X-Approved-By"] is None and "Nikita" not in msg.as_string()  # stays inside the company


def test_ssl_connection_and_kept_message_id(server):
    MailSender(real(smtp_security="ssl", smtp_port=465)).send(mail(message_id="<pp-rfq-1@x>"))
    assert server["calls"][0] == ("ssl", "smtp.firma.rs", 465) and "starttls" not in server["calls"]
    assert server["msg"].get_all("Message-ID") == ["<pp-rfq-1@x>"]


def test_attachment_goes_with_the_letter(server):
    MailSender(real()).send(mail(attachments=(Attachment("Ponuda-1.pdf", b"%PDF-1.4"),)))
    (part,) = server["msg"].iter_attachments()
    assert part.get_filename() == "Ponuda-1.pdf" and part.get_content_type() == "application/pdf"
    assert part.get_content() == b"%PDF-1.4"


@pytest.mark.parametrize(
    "over, text",
    [
        ({"smtp_security": "none"}, "open connection"),
        ({"smtp_host": "mailpit"}, "SMTP_HOST"),
        ({"mail_from": "procurement@demo.local"}, "MAIL_FROM"),
        ({"smtp_password": ""}, "together"),
        ({"mail_allowed_recipients": ""}, "MAIL_ALLOWED_RECIPIENTS"),
        ({"mail_allowed_recipients": "@firma.rs"}, "not on MAIL_ALLOWED"),
    ],
)
def test_refused_before_any_connection(server, over, text):
    with pytest.raises(SendRefused, match=text):
        MailSender(real(**over)).send(mail())
    assert server["calls"] == []


@pytest.mark.parametrize("to", ["", "nobody", "a@b.rs, c@d.rs", "a@b.rs\nBcc: c@d.rs", "x <a@b.rs>, c@d.rs"])
def test_only_one_plain_recipient(server, to):
    with pytest.raises((SendRefused, ValueError)):
        MailSender(real()).send(mail(to=to))
    assert server["msg"] is None


@pytest.mark.parametrize(
    "error, text",
    [
        (smtplib.SMTPAuthenticationError(535, b"no"), "SMTP_USER"),
        (smtplib.SMTPRecipientsRefused({}), "refused the recipient"),
        (ConnectionRefusedError(), "did not take the message"),
        (smtplib.SMTPServerDisconnected("x"), "did not take the message"),
    ],
)
def test_server_trouble_is_said_plainly(server, error, text):
    server["fail"] = error
    with pytest.raises(SendFailed, match=text) as exc:
        MailSender(real()).send(mail())
    assert "secret" not in str(exc.value)


def test_allow_list_forms():
    allowed = frozenset({"@firma.rs", "ana@kupac.rs"})
    assert recipient_allowed("bilo.ko@FIRMA.rs", allowed) and recipient_allowed("ana@kupac.rs", allowed)
    assert not recipient_allowed("x@lazna-firma.rs", allowed) and not recipient_allowed("b@kupac.rs", allowed)
    assert recipient_allowed("x@y.z", frozenset({"*"}))


def test_helpers():
    assert address_of("Ana <ana@kupac.rs>") == "ana@kupac.rs" and address_of("Ana") == ""
    assert config_problem(Settings(_env_file=None)) is None and config_problem(real()) is None
