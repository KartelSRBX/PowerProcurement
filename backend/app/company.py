"""Who the letters and quotes come from: the company's own details, entered in Settings.

Until a name is saved the app signs as a demo, so a letter can never look as if it came from a real firm
that nobody configured."""

from app.config import Settings

DEMO_NAME = "PowerProcurement"
DEMO_SIGN = f"{DEMO_NAME} (demo)"


def sender_name(settings: Settings) -> str:
    """The name the AI is told to write for."""
    return settings.company_name.strip() or DEMO_NAME


def signature(settings: Settings) -> str:
    """The last line of every letter: the company, or the demo mark while none is set."""
    return settings.company_name.strip() or DEMO_SIGN


def pdf_missing(settings: Settings) -> list[str]:
    """Which details a quote PDF cannot do without. While any is missing no PDF is attached to a quote."""
    need = {"name": settings.company_name, "address": settings.company_address, "PIB": settings.company_pib}
    return [label for label, value in need.items() if not value.strip()]


def details(settings: Settings, pib: str, mb: str, account: str | None = None) -> str:
    """The company's address, numbers and contact as they stand in a document, with the labels given."""
    s = settings
    lines = [s.company_address.strip()]
    for label, value in ((pib, s.company_pib), (mb, s.company_mb), (account, s.company_account)):
        if label and value.strip():
            lines.append(f"{label}: {value.strip()}")
    contact = " · ".join(x.strip() for x in (s.company_email, s.company_phone) if x.strip())
    return "\n".join(lines + ([contact] if contact else []))


def valid_pib(pib: str) -> bool:
    """A Serbian tax number: nine digits, the last a check digit (ISO 7064, MOD 11,10)."""
    if len(pib) != 9 or not (pib.isascii() and pib.isdigit()):
        return False
    rest = 10
    for ch in pib[:8]:
        total = (int(ch) + rest) % 10 or 10
        rest = total * 2 % 11
    return (11 - rest) % 10 == int(pib[8])


def net_note(settings: Settings, lang: str) -> str:
    """What follows a price to the customer when the company charges VAT: prices here are without it."""
    if not settings.company_vat_payer:
        return ""
    return " (bez PDV-a)" if lang == "sr" else " (without VAT)"
