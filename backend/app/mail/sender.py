"""The only way mail leaves the application.

- A message needs a named human approver; there is no code path that sends without one.
- In demo mode (default) every message goes to Mailpit, whatever the recipient.
- With real sending enabled, recipients must also be on the allow-list, and the connection to the mail
  server must be encrypted.
"""

import re
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.config import Settings

DEMO_FROM = "procurement@demo.local"
_ADDRESS = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\".]+")


class SendRefused(Exception):
    """The app will not send this: a rule or the configuration forbids it."""


class SendFailed(Exception):
    """The app tried and the mail server did not take the message."""


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    subtype: str = "pdf"  # application/<subtype>


@dataclass(frozen=True)
class OutboundMail:
    to: str
    subject: str
    body: str
    approved_by: str
    message_id: str | None = None  # lets a reply be matched to the letter it answers
    attachments: tuple[Attachment, ...] = field(default=())


def address_of(text: str) -> str:
    """The bare address in 'Name <a@b.rs>' or 'a@b.rs'; empty when there is not exactly one."""
    address = parseaddr(text)[1].strip()
    return address if _ADDRESS.fullmatch(address) else ""


def recipient_allowed(address: str, allowed: frozenset[str]) -> bool:
    """An entry is a full address, a whole domain (@firma.rs) or * for anyone."""
    address = address.lower()
    return "*" in allowed or address in allowed or "@" + address.rpartition("@")[2] in allowed


def config_problem(s: Settings) -> str | None:
    """Why real sending cannot work with these settings, or None. Demo mode never has a problem."""
    if not s.mail_real_send_enabled:
        return None
    if not s.smtp_host.strip() or s.smtp_host == "mailpit":
        return "SMTP_HOST is not set to a real mail server"
    if not address_of(s.mail_from) or address_of(s.mail_from) == DEMO_FROM:
        return "MAIL_FROM is not set to your own address"
    if s.smtp_security == "none":
        return "SMTP_SECURITY must be starttls or ssl: real mail is not sent over an open connection"
    if bool(s.smtp_user) != bool(s.smtp_password):
        return "SMTP_USER and SMTP_PASSWORD have to be set together"
    if not s.allowed_recipients:
        return "MAIL_ALLOWED_RECIPIENTS is empty, so no address may receive mail"
    return None


class MailSender:
    def __init__(self, settings: Settings):
        self.settings = settings

    def send(self, mail: OutboundMail) -> str:
        """Returns where the message went: 'mailpit' or 'smtp'."""
        if not mail.approved_by.strip():
            raise SendRefused("outbound mail needs a human approver")
        if self.settings.mail_real_send_enabled:
            return self._send_real(mail)
        s = self.settings
        msg = self._message(mail, mail.to)
        msg["X-Approved-By"] = mail.approved_by
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.send_message(msg)
        return "mailpit"

    def _message(self, mail: OutboundMail, to: str) -> EmailMessage:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.settings.mail_from, to, mail.subject
        msg["Date"] = formatdate(localtime=False)
        if mail.message_id:
            msg["Message-ID"] = mail.message_id
        msg.set_content(mail.body)
        for a in mail.attachments:
            msg.add_attachment(a.content, maintype="application", subtype=a.subtype, filename=a.filename)
        return msg

    def _send_real(self, mail: OutboundMail) -> str:
        """One message to one recipient over an encrypted connection. The approver's name stays in the audit
        log: it is not put into a header a customer could read."""
        s = self.settings
        to = address_of(mail.to)
        if not to:
            raise SendRefused(f"{mail.to} is not a single valid email address")
        if s.allowed_recipients and not recipient_allowed(to, s.allowed_recipients):
            raise SendRefused(f"{to} is not on MAIL_ALLOWED_RECIPIENTS")
        problem = config_problem(s)
        if problem:
            raise SendRefused(problem)
        msg = self._message(mail, mail.to)
        if s.mail_reply_to.strip():
            msg["Reply-To"] = s.mail_reply_to.strip()
        if not mail.message_id:
            msg["Message-ID"] = make_msgid(domain=address_of(s.mail_from).rpartition("@")[2])
        context = ssl.create_default_context()
        try:
            if s.smtp_security == "ssl":
                smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=30, context=context)
            else:
                smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30)
            with smtp:
                if s.smtp_security == "starttls":
                    smtp.starttls(context=context)
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg, from_addr=address_of(s.mail_from), to_addrs=[to])
        except smtplib.SMTPAuthenticationError as exc:
            raise SendFailed("the mail server did not accept SMTP_USER and SMTP_PASSWORD") from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise SendFailed(f"the mail server refused the recipient {to}") from exc
        except smtplib.SMTPNotSupportedError as exc:
            raise SendFailed(f"the mail server does not support what SMTP_SECURITY asks for: {exc}") from exc
        except ssl.SSLError as exc:
            raise SendFailed(
                "no secure connection to the mail server: check SMTP_PORT and SMTP_SECURITY"
            ) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise SendFailed(f"the mail server did not take the message ({type(exc).__name__})") from exc
        return "smtp"
