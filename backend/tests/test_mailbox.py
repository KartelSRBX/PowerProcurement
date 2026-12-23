from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime

from app.intake.mailbox import EmlDirReader, ImapReader, parse_message
from tests.test_pipeline_e2e import client  # noqa: F401


def raw_mail(subject="Упит за понуду", body="Здраво, треба нам 5 штампача.", attach=False) -> bytes:
    msg = EmailMessage()
    msg["From"] = "Милош <milos@example.rs>"
    msg["To"] = "sales@us.example"
    msg["Subject"] = subject
    msg["Message-ID"] = "<abc123@example.rs>"
    msg["Date"] = format_datetime(datetime(2026, 10, 13, 9, 0, tzinfo=UTC))
    msg.set_content(body)
    if attach:
        msg.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename="spec.pdf")
    return msg.as_bytes()


def test_parse_decodes_cyrillic_headers_and_body():
    mail = parse_message(raw_mail())
    assert mail.subject == "Упит за понуду"
    assert "5 штампача" in mail.body
    assert mail.message_id == "<abc123@example.rs>"
    assert mail.received_at.year == 2026 and mail.received_at.month == 10


def test_parse_takes_text_part_not_attachment():
    mail = parse_message(raw_mail(attach=True))
    assert mail.body.startswith("Здраво")


def test_eml_folder_reader(tmp_path):
    (tmp_path / "a.eml").write_bytes(raw_mail())
    (tmp_path / "ignore.txt").write_text("x")
    assert [m.subject for m in EmlDirReader(tmp_path).fetch_new()] == ["Упит за понуду"]


def test_imap_reader_fetches_unseen_and_logs_out(monkeypatch):
    log = []

    class FakeImap:
        def __init__(self, host, port):
            log.append(("connect", host, port))

        def login(self, u, p):
            log.append(("login", u))

        def select(self, folder):
            log.append(("select", folder))

        def search(self, charset, criterion):
            log.append(("search", criterion))
            return "OK", [b"1 2"]

        def fetch(self, num, spec):
            return "OK", [(b"1 (RFC822 {10}", raw_mail(subject=f"mail {num.decode()}")), b")"]

        def store(self, num, op, flags):
            log.append(("store", num, flags))

        def logout(self):
            log.append(("logout",))

    monkeypatch.setattr("app.intake.mailbox.imaplib.IMAP4_SSL", FakeImap)
    mails = list(ImapReader("imap.example", 993, "u", "p").fetch_new())
    assert [m.subject for m in mails] == ["mail 1", "mail 2"]
    assert ("search", "UNSEEN") in log and log[-1] == ("logout",)


class Box:
    """A mailbox that remembers what was marked as read."""

    def __init__(self, mails: dict[bytes, bytes]):
        self.mails, self.seen = mails, set()

    def __call__(self, host, port):
        return self

    def login(self, u, p): ...
    def select(self, folder): ...
    def logout(self): ...

    def search(self, charset, criterion):
        return "OK", [b" ".join(n for n in self.mails if n not in self.seen)]

    def fetch(self, num, spec):
        if "PEEK" not in spec:
            self.seen.add(num)  # what a real server does
        return "OK", [(b"x", self.mails[num]), b")"]

    def store(self, num, op, flags):
        self.seen.add(num)


def test_an_unknown_encoding_does_not_lose_the_mail(monkeypatch):
    odd = (
        b"From: =?x-none?q?A?= <a@b.rs>\nSubject: Upit\nContent-Type: text/plain; charset=x-unknown\n\n5 kom"
    )
    box = Box({b"1": odd, b"2": raw_mail(subject="two")})
    monkeypatch.setattr("app.intake.mailbox.imaplib.IMAP4_SSL", box)
    mails = list(ImapReader("h", 993, "u", "p").fetch_new())
    assert [m.subject for m in mails] == ["Upit", "two"] and mails[0].body == "5 kom"
    assert box.seen == {b"1", b"2"}


def test_a_mail_that_was_not_stored_stays_unread_and_the_rest_goes_on(client, monkeypatch):  # noqa: F811
    from app.config import Settings
    from app.intake.poll import run
    from app.models import InboxEmail

    class Ai:
        def extract(self, prompt, variables, schema):
            if variables["subject"] == "bad":
                raise RuntimeError("the model is down")
            parsed = schema(
                is_request=False, language="sr", category="other", items=[], questions=[], confidence=0.9
            )
            from app.ai.base import AIResult

            return AIResult(parsed, "fake", prompt.id, prompt.version)

    a = raw_mail(subject="bad").replace(b"abc123", b"a1")
    b = raw_mail(subject="good").replace(b"abc123", b"b2")
    box = Box({b"1": a, b"2": b})
    monkeypatch.setattr("app.intake.mailbox.imaplib.IMAP4_SSL", box)
    session, reader = client.session, ImapReader("h", 993, "u", "p")
    assert run(session, reader, Ai(), Settings(_env_file=None), "imap") == 1
    assert box.seen == {b"2"}  # the first is offered again
    assert session.query(InboxEmail).count() == 2  # and is visible in Mail meanwhile


def test_mails_without_a_message_id_stay_two_mails():
    one, two = (
        raw_mail(body=t).replace(b"Message-ID: <abc123@example.rs>\n", b"") for t in ("prvo", "drugo")
    )
    a, b = parse_message(one).message_id, parse_message(two).message_id
    assert a and b and a != b and a == parse_message(one).message_id


def html_mail(attach: bool) -> bytes:
    msg = EmailMessage()
    msg["From"], msg["Subject"] = "a@b.rs", "Ponuda"
    msg.set_content(
        "<html><head><style>p{color:red}</style></head><body><p>Poštovani,</p><table><tr><td>Kabl</td>"
        "<td>12,50&nbsp;EUR</td></tr></table><p>Rok 5 dana</p></body></html>",
        subtype="html",
    )
    if attach:
        msg.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename="spec.pdf")
    return msg.as_bytes()


def test_an_html_mail_becomes_plain_text_with_and_without_an_attachment():
    for attach in (False, True):
        body = parse_message(html_mail(attach)).body
        assert "Poštovani," in body and "Kabl | 12,50 EUR" in body and "Rok 5 dana" in body
        assert "<" not in body and "color" not in body
