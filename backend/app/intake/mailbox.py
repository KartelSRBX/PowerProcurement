"""Where incoming emails come from. Reading is read-only with respect to the outside world:
no adapter here can send anything."""

import email
import hashlib
import imaplib
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from email.errors import HeaderParseError
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class InboundEmail:
    message_id: str
    sender: str
    subject: str
    body: str
    received_at: datetime
    in_reply_to: str = ""
    references: str = ""


class MailboxReader(Protocol):
    def fetch_new(self) -> Iterator[InboundEmail]: ...

    def keep_unread(self) -> None:
        """Said by the caller while it holds a mail it could not store: offer it again next time."""


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except (LookupError, UnicodeError, HeaderParseError):  # an encoding nobody knows: show it as it came
        return str(value)


class _Html(HTMLParser):
    """The words of an HTML mail, one block per line and table cells separated by a bar."""

    BLOCKS = {"p", "div", "br", "tr", "table", "li", "ul", "ol", "h1", "h2", "h3", "h4", "blockquote", "hr"}
    SILENT = {"script", "style", "title"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.silent = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SILENT:
            self.silent += 1
        elif tag in self.BLOCKS:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag in self.SILENT:
            self.silent = max(0, self.silent - 1)
        elif tag in self.BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.silent:
            self.out.append(re.sub(r"\s+", " ", data))


def html_text(html: str) -> str:
    parser = _Html()
    parser.feed(html)
    parser.close()
    lines = [re.sub(r"\s+", " ", ln).strip().removeprefix("| ") for ln in "".join(parser.out).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _own_parts(msg: Message) -> Iterator[Message]:
    """The parts that are the letter itself, without attached files and attached letters."""
    if msg.get_filename() or msg.get_content_disposition() == "attachment":
        return
    if msg.get_content_maintype() == "multipart" and msg.is_multipart():
        for part in msg.get_payload():
            yield from _own_parts(part)
    elif msg.get_content_maintype() == "text":
        yield msg


def _text_body(msg: Message) -> str:
    html = ""
    for part in _own_parts(msg):
        text = _payload_text(part)
        if part.get_content_subtype() == "html":
            html = html or html_text(text)
        elif text:
            return text
    return html


def _payload_text(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        return ""
    try:
        return payload.decode(part.get_content_charset() or "utf-8", errors="replace").strip()
    except LookupError:  # an encoding name Python does not know
        return payload.decode("utf-8", errors="replace").strip()


def parse_message(raw: bytes) -> InboundEmail:
    msg = email.message_from_bytes(raw)
    try:
        received = parsedate_to_datetime(msg["Date"])
    except (TypeError, ValueError):
        received = datetime.now(UTC)
    # Without a Message-ID the mail itself is its identity, so that two such mails stay two.
    message_id = str(msg["Message-ID"] or "").strip()[:255]
    return InboundEmail(
        message_id=message_id or f"<no-id-{hashlib.sha256(raw).hexdigest()[:32]}@powerprocurement.local>",
        sender=_decode(msg["From"]),
        subject=_decode(msg["Subject"]),
        body=_text_body(msg),
        received_at=received,
        in_reply_to=(msg["In-Reply-To"] or "").strip(),
        references=" ".join((msg["References"] or "").split()),
    )


class EmlDirReader:
    """Demo source: .eml files in a folder. Used because Mailpit speaks SMTP/POP3, not IMAP."""

    def __init__(self, directory: Path):
        self.directory = directory

    def fetch_new(self) -> Iterator[InboundEmail]:
        for path in sorted(self.directory.glob("*.eml")):
            yield parse_message(path.read_bytes())

    def keep_unread(self) -> None:
        """The files stay where they are anyway."""


class ImapReader:
    """Reads UNSEEN messages from an IMAP mailbox. A mail is marked as read only after the caller has taken it
    and come back for the next one, so nothing is lost when storing fails. Not yet exercised against a real
    server."""

    def __init__(
        self, host: str, port: int, user: str, password: str, folder: str = "INBOX", ssl: bool = True
    ):
        self.host, self.port, self.user, self.password = host, port, user, password
        self.folder, self.ssl = folder, ssl
        self._keep = False

    def keep_unread(self) -> None:
        self._keep = True

    def fetch_new(self) -> Iterator[InboundEmail]:
        cls = imaplib.IMAP4_SSL if self.ssl else imaplib.IMAP4
        conn = cls(self.host, self.port)
        try:
            conn.login(self.user, self.password)
            conn.select(self.folder)
            _, data = conn.search(None, "UNSEEN")
            for num in data[0].split():
                try:
                    _, parts = conn.fetch(num, "(BODY.PEEK[])")  # PEEK: does not mark it as read
                    mail = parse_message(next(p[1] for p in parts if isinstance(p, tuple)))
                except Exception as exc:  # noqa: BLE001 - one odd mail must not hold up the rest
                    print(f"a mail could not be read and stays unread: {exc!r}", file=sys.stderr)
                    continue
                self._keep = False
                yield mail
                if not self._keep:
                    conn.store(num, "+FLAGS", "\\Seen")
        finally:
            try:
                conn.logout()
            except imaplib.IMAP4.error:
                pass
