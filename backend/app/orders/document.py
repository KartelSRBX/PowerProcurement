"""The order to a supplier as a document: a PDF to read and an Excel file with the same lines.

Everything comes from the supplier's saved offer; what the offer does not say is left out, not guessed. The
Excel file is laid out so that a program can read it without AI (PowerImport does): label and value side by
side above the table, one heading row, one row per item, and numbers are numbers."""

import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.company import details, pdf_missing
from app.config import Settings
from app.duty.service import normalize_code
from app.models import Offer, OfferLine, OrderFile, PurchaseOrder, RequestItem, Supplier
from app.money import money
from app.pdf_layout import Sheet, day
from app.pricing.offer_cost import saved_for
from app.rfq.templates import fmt_qty, pick_language

Kind = Literal["pdf", "xlsx"]
MIME = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

TEXT = {
    "sr": {
        "title": "NARUDŽBENICA",
        "name": "Narudžbenica",
        "no": "Broj",
        "date": "Datum",
        "ref": "Upit",
        "buyer": "Kupac",
        "supplier": "Dobavljač",
        "country": "Zemlja dobavljača",
        "pib": "PIB",
        "mb": "Matični broj",
        "currency": "Valuta",
        "item": "Opis",
        "code": "Šifra",
        "qty": "Količina",
        "uom": "JM",
        "unit": "Cena/jed.",
        "amount": "Iznos",
        "hs": "Tarifni broj",
        "items": "Vrednost stavki",
        "extra": "Ostali troškovi po ponudi",
        "discount": "Popust po ponudi",
        "rounding": "Zaokruživanje",
        "total": "Ukupno",
        "terms": "Uslovi",
        "incoterm": "Paritet: {x}",
        "delivery": "Rok isporuke: {d} dana od porudžbine, do {until}",
        "payment": "Plaćanje: {d} dana, prema vašoj ponudi",
        "payment_now": "Plaćanje: odmah, prema vašoj ponudi",
        "offer": "Cene i uslovi su prema vašoj ponudi primljenoj {day}",
        "quote_no": "Molimo vas da broj narudžbenice navedete u svim dokumentima uz robu.",
        "draft": "nacrt",
        "page": "Strana",
    },
    "en": {
        "title": "PURCHASE ORDER",
        "name": "Purchase order",
        "no": "No.",
        "date": "Date",
        "ref": "Inquiry",
        "buyer": "Buyer",
        "supplier": "Supplier",
        "country": "Supplier's country",
        "pib": "Tax no. (PIB)",
        "mb": "Reg. no.",
        "currency": "Currency",
        "item": "Description",
        "code": "Part no.",
        "qty": "Quantity",
        "uom": "Unit",
        "unit": "Unit price",
        "amount": "Amount",
        "hs": "HS code",
        "items": "Value of the items",
        "extra": "Other costs in your offer",
        "discount": "Discount in your offer",
        "rounding": "Rounding",
        "total": "Total",
        "terms": "Terms",
        "incoterm": "Delivery terms: {x}",
        "delivery": "Delivery: {d} days from the order, by {until}",
        "payment": "Payment: {d} days, as in your offer",
        "payment_now": "Payment: at once, as in your offer",
        "offer": "Prices and terms are those of your offer received on {day}",
        "quote_no": "Please put the order number on every document that goes with the goods.",
        "draft": "draft",
        "page": "Page",
    },
}


# Units as customers write them, by the language of the order. Metric ones (kg, m, l) are the same in both.
UNITS = {
    "en": {
        "pcs": ("kom", "komad", "komada", "komadi"),
        "pack": ("pak", "pakovanje", "pakovanja", "paket", "paketa"),
        "box": ("kut", "kutija", "kutije"),
        "pair": ("par", "pari", "para"),
        "set": ("komplet", "kompleta", "garnitura", "set"),
        "roll": ("rol", "rolna", "rolne", "rolni"),
        "bag": ("dzak", "dzaka", "dzakova", "vreca", "vrece"),
        "pallet": ("pal", "paleta", "palete"),
        "m": ("metar", "metara", "metra"),
        "l": ("lit", "litar", "litara", "litra"),
    },
    "sr": {"kom": ("pc", "pcs", "piece", "pieces", "ea")},
}


def unit_name(unit: str | None, lang: str) -> str | None:
    """The unit in the language of the order; one we do not know stays as the customer wrote it."""
    plain = (unit or "").strip().rstrip(".").casefold().translate(str.maketrans("žšćč", "zscc"))
    return next((name for name, others in UNITS.get(lang, {}).items() if plain in others), unit)


@dataclass(frozen=True)
class OrderLine:
    description: str
    part_number: str | None
    quantity: float | None
    unit: str | None
    unit_price: float | None  # in the offer's currency; None when the offer has only a total
    hs_code: str | None = None  # as a person entered it in the calculation of this offer

    @property
    def amount(self) -> float | None:
        if self.unit_price is None or not self.quantity:
            return None
        return round(self.unit_price * self.quantity + 1e-9, 2)


@dataclass(frozen=True)
class OrderDoc:
    lang: str
    number: str
    ref: str
    issued: date
    supplier: str
    supplier_email: str
    country: str
    lines: list[OrderLine]
    currency: str
    total: float
    incoterm: str | None
    lead_days: int
    payment_days: int | None
    offered: date | None

    @property
    def deliver_by(self) -> date:
        return self.issued + timedelta(days=self.lead_days)

    def sums(self) -> list[tuple[str, float]]:
        """(label key, amount). When every line is priced, what separates them from the offer's total is
        named; it is never spread over the lines."""
        amounts = [ln.amount for ln in self.lines]
        if not amounts or None in amounts:
            return [("total", self.total)]
        items = round(sum(amounts), 2)
        rest = round(self.total - items, 2)
        if not rest:
            return [("total", self.total)]
        kind = "rounding" if abs(rest) < 1 else "extra" if rest > 0 else "discount"
        return [("items", items), (kind, rest), ("total", self.total)]

    def terms(self) -> list[str]:
        t = TEXT[self.lang]
        out = [t["incoterm"].format(x=self.incoterm)] if self.incoterm else []
        out.append(t["delivery"].format(d=self.lead_days, until=day(self.deliver_by, self.lang)))
        if self.payment_days is not None:
            out.append(t["payment" if self.payment_days else "payment_now"].format(d=self.payment_days))
        return out

    def closing(self) -> list[str]:
        t = TEXT[self.lang]
        said = [t["offer"].format(day=day(self.offered, self.lang))] if self.offered else []
        return [*said, t["quote_no"]]


def order_number(request_id: int, order_id: int) -> str:
    return f"PO-{request_id:05d}-{order_id}"


def _hs_codes(session: Session, offer_id: int) -> dict[str, str]:
    """Tariff codes from the saved calculation, by item description; two codes for one name mean none."""
    saved = saved_for(session, offer_id)
    found: dict[str, set[str]] = {}
    for ln in saved.inputs.get("lines", []) if saved else []:
        if code := normalize_code(ln.get("hs_code") or ""):
            found.setdefault(ln["description"].strip().casefold(), set()).add(code)
    return {name: codes.pop() for name, codes in found.items() if len(codes) == 1}


def build(
    session: Session, request_id: int, offer: Offer, sup: Supplier, today: date, order_id: int | None = None
) -> OrderDoc:
    """The order as it follows from the offer. Without an order id it is a draft and says so."""
    lang = pick_language(sup.languages)
    items = session.scalars(
        select(RequestItem).where(RequestItem.request_id == request_id).order_by(RequestItem.id)
    )
    prices = {
        ln.item_id: ln.unit_price
        for ln in session.scalars(select(OfferLine).where(OfferLine.offer_id == offer.id))
    }
    codes = _hs_codes(session, offer.id)
    received = offer.received_at
    return OrderDoc(
        lang=lang,
        number=order_number(request_id, order_id)
        if order_id
        else f"PO-{request_id:05d} ({TEXT[lang]['draft']})",
        ref=f"PP-{request_id:05d}",
        issued=today,
        supplier=sup.name,
        supplier_email=sup.email,
        country=sup.country,
        lines=[
            OrderLine(
                i.description,
                i.part_number,
                i.quantity,
                unit_name(i.unit, lang),
                prices.get(i.id),
                codes.get(i.description.strip().casefold()),
            )
            for i in items
        ],
        currency=offer.currency,
        total=offer.total_price,
        incoterm=" ".join(x for x in (offer.incoterm, offer.incoterm_place) if x) if offer.incoterm else None,
        lead_days=offer.lead_time_days,
        payment_days=offer.payment_days,
        offered=received.date() if isinstance(received, datetime) else None,
    )


def unit_price(value: float, lang: str) -> str:
    """Two decimals, or as many as the supplier's price has (up to six)."""
    digits = next((n for n in range(2, 6) if round(value, n) == round(value, 6)), 6)
    return money(value, lang, digits)


def render_pdf(settings: Settings, doc: OrderDoc) -> bytes:
    t, lang, name = TEXT[doc.lang], doc.lang, settings.company_name.strip()
    sheet = Sheet()
    sheet.head(
        t["title"],
        [(t["no"], doc.number), (t["date"], day(doc.issued, lang)), (t["ref"], doc.ref)],
        (t["buyer"], name, details(settings, t["pib"], t["mb"])),
        (t["supplier"], doc.supplier, f"{doc.country}\n{doc.supplier_email}"),
    )
    priced = any(ln.unit_price is not None for ln in doc.lines)
    coded = any(ln.hs_code for ln in doc.lines)
    columns = [("#", 9), (t["item"], 0), (t["code"], 27)]
    columns += [(t["hs"], 28)] if coded else []
    columns += [(t["qty"], 24)] + ([(t["unit"], 24), (t["amount"], 27)] if priced else [])
    rows = []
    for n, ln in enumerate(doc.lines, start=1):
        row = [str(n), ln.description, ln.part_number or ""] + ([ln.hs_code or ""] if coded else [])
        row.append(" ".join(x for x in (fmt_qty(ln.quantity), ln.unit) if x))
        if priced:
            row.append("–" if ln.unit_price is None else unit_price(ln.unit_price, lang))
            row.append("–" if ln.amount is None else money(ln.amount, lang))
        rows.append(row)
    sheet.table([c for c, _ in columns], [w for _, w in columns], rows, left=4 if coded else 3)
    sheet.sums([(t[key], f"{money(value, lang)} {doc.currency}") for key, value in doc.sums()])
    sheet.notes(t["terms"], [*doc.terms(), *doc.closing()])
    return sheet.build(f"{t['name']} {doc.number}", name, f"{name} · {doc.number}", t["page"])


def render_xlsx(settings: Settings, doc: OrderDoc) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    t = TEXT[doc.lang]
    wb = Workbook()
    ws = wb.active
    ws.title = t["name"]
    bold = Font(name="Calibri", bold=True)
    right = Alignment(horizontal="right")

    def put(row: int, col: int, value, font: Font | None = None):
        cell = ws.cell(row, col, value)
        if isinstance(value, str):
            cell.data_type = "s"  # a name that starts with = is a name, not a formula
        if font:
            cell.font = font
        return cell

    heading = f"{t['name']} {t['no'] if doc.lang == 'en' else 'br.'} {doc.number}"
    put(1, 1, heading, Font(name="Calibri", bold=True, size=14))
    facts = [
        (t["date"], doc.issued.isoformat() if doc.lang == "en" else day(doc.issued, "sr")),
        (t["buyer"], settings.company_name.strip()),
        ("PIB", settings.company_pib.strip()),
        (t["supplier"], doc.supplier),
        (t["country"], doc.country),
        (t["currency"], doc.currency),
        *(tuple(x.split(": ", 1)) for x in doc.terms()),
        (t["ref"], doc.ref),
    ]
    for n, (label, value) in enumerate(facts, start=2):
        put(n, 1, label)
        put(n, 2, value)
    top = len(facts) + 3
    columns = ("code", "item", "hs", "qty", "uom", "unit", "amount")
    for col, key in enumerate(columns, start=1):
        cell = put(top, col, t[key], bold)
        cell.fill = PatternFill("solid", fgColor="D9E2EC")
        if key in ("qty", "unit", "amount"):
            cell.alignment = right
    row = top
    for ln in doc.lines:
        row += 1
        values = (ln.part_number, ln.description, ln.hs_code, ln.quantity, ln.unit, ln.unit_price, ln.amount)
        for col, value in enumerate(values, start=1):
            if value is not None:
                put(row, col, value)
        ws.cell(row, 2).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row, 6).number_format = "#,##0.00####"
        ws.cell(row, 7).number_format = "#,##0.00"
    for key, value in doc.sums():
        row += 1
        put(row, 1, t[key], bold if key == "total" else None)
        put(row, 7, value, bold if key == "total" else None).number_format = "#,##0.00"
    for line in doc.closing():
        row += 1
        put(row + 1, 1, line)
    for col, width in zip("ABCDEFG", (22, 52, 14, 11, 8, 13, 14), strict=True):
        ws.column_dimensions[col].width = width
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def files(settings: Settings, doc: OrderDoc) -> dict[str, tuple[str, bytes]]:
    """{kind: (file name, content)}; none while the buyer's own details are missing in Settings."""
    if pdf_missing(settings):
        return {}
    name = f"{'Narudzbenica' if doc.lang == 'sr' else 'Purchase-order'}-{doc.number}"
    return {
        "pdf": (f"{name}.pdf", render_pdf(settings, doc)),
        "xlsx": (f"{name}.xlsx", render_xlsx(settings, doc)),
    }


def sent_file(session: Session, order_id: int, kind: Kind) -> OrderFile | None:
    return session.scalar(select(OrderFile).where(OrderFile.order_id == order_id, OrderFile.kind == kind))


def number_of(po: PurchaseOrder) -> str:
    return order_number(po.request_id, po.id)
