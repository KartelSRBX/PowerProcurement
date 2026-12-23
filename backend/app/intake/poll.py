"""One polling pass: read new mail, parse it, store it.  uv run python -m app.intake.poll [--dir DIR]"""

import argparse
import sys
from pathlib import Path

from app.ai import make_adapter
from app.config import get_settings
from app.crm.service import route_incoming
from app.db import get_session
from app.intake.mailbox import EmlDirReader, ImapReader, MailboxReader
from app.intake.service import intake_email


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, help="read .eml files from this folder instead of IMAP")
    args = parser.parse_args()
    s = get_settings()
    reader: MailboxReader
    if args.dir:
        reader = EmlDirReader(args.dir)
    elif s.imap_host:
        reader = ImapReader(s.imap_host, s.imap_port, s.imap_user, s.imap_password, s.imap_folder, s.imap_ssl)
    else:
        print("No IMAP_HOST configured and no --dir given.")
        return 2
    session = next(get_session())
    adapter = make_adapter(s)
    source = "eml" if args.dir else "imap"
    return run(session, reader, adapter, s, source)


def run(session, reader: MailboxReader, adapter, settings, source: str) -> int:
    """One mail that fails does not stop the others: it stays unread and is tried again next time.
    Returns 1 when that happened, so that a scheduler notices."""
    failed = 0
    for mail in reader.fetch_new():
        try:
            stored, route = route_incoming(session, mail, source)
            if stored.route != "customer":  # a supplier's answer is not a customer request
                if route is not None:
                    print(f"mail {stored.id}\t{stored.route}\t{stored.route_reason}\t{stored.subject}")
                continue
            row = intake_email(session, adapter, settings, mail)
            print(f"{row.id}\t{row.status}\t{row.confidence:.2f}\t{row.subject}")
        except Exception as exc:  # noqa: BLE001 - see above
            session.rollback()
            reader.keep_unread()
            failed += 1
            print(f"a mail was not processed and stays unread: {exc!r}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
