"""The customer quote as a PDF: the seller's details, the items, the price, VAT and terms.

Every figure comes from the saved quote. The PDF is made when the quote is approved and the copy that was
sent is kept, so changing the company's details later does not change what the customer received."""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.company import details, pdf_missing
from app.config import Settings
from app.models import CustomerQuote, CustomerRequest, Offer, OfferLine, QuoteFile, RequestItem
from app.money import money
from app.pdf_layout import Sheet, day
from app.quotes.templates import VALID_DAYS
from app.rfq.templates import fmt_qty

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


def render(
    settings: Settings,
    quote: CustomerQuote,
    lines: list[Line],
    buyer: str,
    lead_days: int,
    issued: date,
) -> bytes:
    lang = quote.language if quote.language in TEXT else "en"
    t, cur, number = TEXT[lang], quote.currency, quote_number(quote)
    until = day(issued + timedelta(days=VALID_DAYS), lang)
    name = settings.company_name.strip()
    sheet = Sheet()
    sheet.head(
        t["title"],
        [(t["no"], number), (t["date"], day(issued, lang)), (t["valid"], until)],
        (t["seller"], name, details(settings, t["pib"], t["mb"], t["account"])),
        (t["buyer"], buyer, ""),
    )

    priced = all(ln.amount is not None for ln in lines) and bool(lines)
    rows = []
    for n, ln in enumerate(lines, start=1):
        row = [str(n), ln.description, ln.part_number or "", fmt_qty(ln.quantity)]
        if priced:
            unit = ln.amount / ln.quantity
            digits = 2 if round(unit, 2) * ln.quantity == ln.amount else 4
            row += [money(unit, lang, digits), money(ln.amount, lang)]
        rows.append(row)
    header = ["#", t["item"], t["code"], t["qty"]] + ([t["unit"], t["amount"]] if priced else [])
    sheet.table(header, [11, 0, 30, 20] + ([27, 30] if priced else []), rows, left=3)

    net, vat, gross = totals(quote.price, quote.vat_rate)
    if quote.vat_rate is None:
        sheet.sums([(t["total"], f"{money(net, lang)} {cur}")])
    else:
        sheet.sums(
            [
                (t["net"], f"{money(net, lang)} {cur}"),
                (f"{t['vat']} {fmt_qty(quote.vat_rate)}%", f"{money(vat, lang)} {cur}"),
                (t["gross"], f"{money(gross, lang)} {cur}"),
            ]
        )
    notes = [t["lead"].format(d=lead_days), t["validity"].format(d=VALID_DAYS, until=until)]
    notes.append(f"{t['ref']}: PP-{quote.request_id:05d}")
    if quote.vat_rate is None:
        notes.append(t["vat_off" if settings.company_vat_payer else "no_vat"])
    if priced:
        notes.append(t["rounded"])
    sheet.notes(t["terms"], notes)
    return sheet.build(f"{t['title']} {number}", name, f"{name} · {number}", t["page"])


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
