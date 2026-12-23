"""The customer quote as a PDF: the seller's details, the items, the price, VAT and terms.

Every figure comes from the saved quote. The PDF is made when the quote is approved and the copy that was
sent is kept, so changing the company's details later does not change what the customer received."""

import io
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.company import pdf_missing
from app.config import Settings
from app.models import CustomerQuote, CustomerRequest, Offer, OfferLine, QuoteFile, RequestItem
from app.quotes.templates import VALID_DAYS
from app.rfq.templates import fmt_qty

FONTS = Path(__file__).parent / "fonts"
ACCENT = colors.HexColor("#1f4e79")
GRID = colors.HexColor("#c9d1d9")
MUTED = colors.HexColor("#57606a")

TEXT = {
    "sr": {
        "title": "PONUDA",
        "no": "Broj",
        "date": "Datum",
        "valid": "Važi do",
        "seller": "Prodavac",
        "buyer": "Kupac",
        "pib": "PIB",
        "mb": "Matični broj",
        "account": "Tekući račun",
        "item": "Opis",
        "code": "Šifra",
        "qty": "Količina",
        "unit": "Cena/jed.",
        "amount": "Iznos",
        "net": "Osnovica (bez PDV-a)",
        "vat": "PDV",
        "gross": "Ukupno sa PDV-om",
        "total": "Ukupno za plaćanje",
        "terms": "Uslovi",
        "lead": "Rok isporuke: {d} dana od porudžbine",
        "validity": "Ponuda važi {d} dana, do {until}",
        "no_vat": "Prodavac nije u sistemu PDV-a; PDV nije obračunat.",
        "vat_off": "PDV nije obračunat.",
        "rounded": "Jedinične cene su zaokružene; merodavan je iznos.",
        "page": "Strana",
        "ref": "Vaš upit",
    },
    "en": {
        "title": "QUOTATION",
        "no": "No.",
        "date": "Date",
        "valid": "Valid until",
        "seller": "Seller",
        "buyer": "Customer",
        "pib": "Tax no. (PIB)",
        "mb": "Reg. no.",
        "account": "Bank account",
        "item": "Description",
        "code": "Part no.",
        "qty": "Quantity",
        "unit": "Unit price",
        "amount": "Amount",
        "net": "Net (without VAT)",
        "vat": "VAT",
        "gross": "Total with VAT",
        "total": "Total to pay",
        "terms": "Terms",
        "lead": "Lead time: {d} days from order",
        "validity": "This offer is valid for {d} days, until {until}",
        "no_vat": "The seller is not registered for VAT; no VAT is charged.",
        "vat_off": "No VAT is charged.",
        "rounded": "Unit prices are rounded; the amount prevails.",
        "page": "Page",
        "ref": "Your request",
    },
}


@dataclass(frozen=True)
class Line:
    description: str
    part_number: str | None
    quantity: float | None
    amount: float | None  # without VAT, in the quote's currency; None when the quote has only a total


def money(value: float, lang: str, digits: int = 2) -> str:
    """1.234,50 in Serbian, 1,234.50 in English."""
    text = f"{value:,.{digits}f}"
    return text.translate(str.maketrans(",.", ".,")) if lang == "sr" else text


def split_amount(total: float, weights: list[float]) -> list[float]:
    """Share a total over the lines by weight, in whole cents that add up to it exactly."""
    cents, base = round(total * 100), sum(weights)
    if base <= 0:
        raise ValueError("weights must add up to a positive number")
    exact = [cents * w / base for w in weights]
    out = [int(x) for x in exact]
    by_remainder = sorted(range(len(out)), key=lambda i: exact[i] - out[i], reverse=True)
    for i in by_remainder[: cents - sum(out)]:
        out[i] += 1
    return [c / 100 for c in out]


def quote_lines(session: Session, quote: CustomerQuote) -> list[Line]:
    """The items of the quote. When the supplier priced every one of them, the customer price is shared over
    them in the same proportions (one markup on everything); otherwise the lines carry no amounts."""
    items = list(
        session.scalars(
            select(RequestItem).where(RequestItem.request_id == quote.request_id).order_by(RequestItem.id)
        )
    )
    prices = {
        ln.item_id: ln.unit_price
        for ln in session.scalars(select(OfferLine).where(OfferLine.offer_id == quote.offer_id))
    }
    weights = [(prices.get(i.id) or 0) * (i.quantity or 0) for i in items]
    amounts: list[float | None] = [None] * len(items)
    if items and all(w > 0 for w in weights):
        amounts = list(split_amount(quote.price, weights))
    return [Line(i.description, i.part_number, i.quantity, a) for i, a in zip(items, amounts, strict=True)]


def totals(price: float, vat_rate: float | None) -> tuple[float, float, float]:
    """(net, VAT, gross), each rounded to the cent."""
    net = round(price, 2)
    vat = round(net * (vat_rate or 0) / 100 + 1e-9, 2)
    return net, vat, round(net + vat, 2)


def quote_number(quote: CustomerQuote) -> str:
    return f"PP-{quote.request_id:05d}-{quote.id}"


def filename(quote: CustomerQuote) -> str:
    return f"{'Ponuda' if quote.language == 'sr' else 'Quotation'}-{quote_number(quote)}.pdf"


@lru_cache
def _fonts() -> None:
    pdfmetrics.registerFont(TTFont("PP", FONTS / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("PP-Bold", FONTS / "DejaVuSans-Bold.ttf"))


def render(
    settings: Settings,
    quote: CustomerQuote,
    lines: list[Line],
    buyer: str,
    lead_days: int,
    issued: date,
) -> bytes:
    _fonts()
    lang = quote.language if quote.language in TEXT else "en"
    t = TEXT[lang]
    base = ParagraphStyle("base", fontName="PP", fontSize=9, leading=12.5)
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=MUTED)
    bold = ParagraphStyle("bold", parent=base, fontName="PP-Bold")
    right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
    right_bold = ParagraphStyle("right_bold", parent=right, fontName="PP-Bold")
    head = ParagraphStyle("head", parent=base, fontName="PP-Bold", fontSize=8, textColor=colors.white)
    head_right = ParagraphStyle("head_right", parent=head, alignment=TA_RIGHT)
    title = ParagraphStyle(
        "title", parent=base, fontName="PP-Bold", fontSize=20, leading=24, textColor=ACCENT
    )
    p = lambda text, style=base: Paragraph(escape(str(text)).replace("\n", "<br/>"), style)  # noqa: E731
    day = lambda d: d.strftime("%d.%m.%Y.") if lang == "sr" else d.strftime("%d %b %Y")  # noqa: E731
    until = issued + timedelta(days=VALID_DAYS)

    s = settings
    seller = [s.company_address.strip()]
    for label, value in (
        (t["pib"], s.company_pib),
        (t["mb"], s.company_mb),
        (t["account"], s.company_account),
    ):
        if value.strip():
            seller.append(f"{label}: {value.strip()}")
    contact = " · ".join(x.strip() for x in (s.company_email, s.company_phone) if x.strip())
    if contact:
        seller.append(contact)

    width = A4[0] - 36 * mm
    facts = Table(
        [
            [p(t["no"], small), p(quote_number(quote), right_bold)],
            [p(t["date"], small), p(day(issued), right)],
            [p(t["valid"], small), p(day(until), right)],
        ],
        colWidths=[24 * mm, 46 * mm],
        style=[("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)],
    )
    story = [
        Table(
            [[p(t["title"], title), facts]],
            colWidths=[width - 70 * mm, 70 * mm],
            style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0)],
        ),
        Spacer(1, 6 * mm),
        Table(
            [
                [p(t["seller"], small), p(t["buyer"], small)],
                [[p(s.company_name.strip(), bold), p("\n".join(seller))], [p(buyer, bold)]],
            ],
            colWidths=[width / 2] * 2,
            style=[
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("LINEABOVE", (0, 0), (-1, 0), 0.8, ACCENT),
            ],
        ),
        Spacer(1, 7 * mm),
    ]

    priced = all(ln.amount is not None for ln in lines) and bool(lines)
    header = ["#", t["item"], t["code"], t["qty"]] + ([t["unit"], t["amount"]] if priced else [])
    widths = [11 * mm, 0, 30 * mm, 20 * mm] + ([27 * mm, 30 * mm] if priced else [])
    widths[1] = width - sum(widths)
    rows = [[p(h, head if n < 3 else head_right) for n, h in enumerate(header)]]
    for n, ln in enumerate(lines, start=1):
        row = [p(n), p(ln.description), p(ln.part_number or ""), p(fmt_qty(ln.quantity), right)]
        if priced:
            unit = ln.amount / ln.quantity
            digits = 2 if round(unit, 2) * ln.quantity == ln.amount else 4
            row += [p(money(unit, lang, digits), right), p(money(ln.amount, lang), right)]
        rows.append(row)
    story.append(
        Table(
            rows,
            colWidths=widths,
            repeatRows=1,
            style=[
                ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, GRID),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ],
        )
    )
    net, vat, gross = totals(quote.price, quote.vat_rate)
    cur = quote.currency
    if quote.vat_rate is None:
        sums = [[p(t["total"], bold), p(f"{money(net, lang)} {cur}", right_bold)]]
    else:
        sums = [
            [p(t["net"]), p(f"{money(net, lang)} {cur}", right)],
            [p(f"{t['vat']} {fmt_qty(quote.vat_rate)}%"), p(f"{money(vat, lang)} {cur}", right)],
            [p(t["gross"], bold), p(f"{money(gross, lang)} {cur}", right_bold)],
        ]
    box = Table(
        sums,
        colWidths=[46 * mm, 44 * mm],
        hAlign="RIGHT",
        style=TableStyle([("LINEABOVE", (0, -1), (-1, -1), 0.8, ACCENT)]),
    )
    notes = [t["lead"].format(d=lead_days), t["validity"].format(d=VALID_DAYS, until=day(until))]
    notes.append(f"{t['ref']}: PP-{quote.request_id:05d}")
    if quote.vat_rate is None:
        notes.append(t["vat_off" if s.company_vat_payer else "no_vat"])
    if priced:
        notes.append(t["rounded"])
    story += [Spacer(1, 4 * mm), box, Spacer(1, 8 * mm), p(t["terms"], bold)]
    story += [p(note) for note in notes]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("PP", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, f"{s.company_name.strip()} · {quote_number(quote)}"[:110])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{t['page']} {doc.page}")
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=f"{t['title']} {quote_number(quote)}",
        author=s.company_name.strip(),
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def build(session: Session, settings: Settings, quote: CustomerQuote, today: date | None = None) -> bytes:
    """The PDF for a quote as it stands now."""
    missing = pdf_missing(settings)
    if missing:
        raise ValueError(f"enter your company's details in Settings first: {', '.join(missing)}")
    req = session.get(CustomerRequest, quote.request_id)
    name = (req.parsed or {}).get("customer_name")
    buyer = f"{name}\n{req.sender}" if name else req.sender
    lead = session.get(Offer, quote.offer_id).lead_time_days
    return render(settings, quote, quote_lines(session, quote), buyer, lead, today or date.today())


def sent_file(session: Session, quote_id: int) -> QuoteFile | None:
    return session.scalar(select(QuoteFile).where(QuoteFile.quote_id == quote_id))
