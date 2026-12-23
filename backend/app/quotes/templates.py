from app.company import DEMO_SIGN
from app.money import money
from app.rfq.templates import ItemLine, fmt_qty

VALID_DAYS = 14  # the letter and the PDF state the same validity


def _lines(items: list[ItemLine]) -> str:
    return "\n".join(f"- {fmt_qty(i.quantity)} x {i.description}" for i in items)


def quote_letter(
    lang: str,
    items: list[ItemLine],
    price: float,
    currency: str,
    lead_days: int,
    ref: str,
    sign: str = DEMO_SIGN,
    net: str = "",
) -> tuple[str, str]:
    """`net` is the note that the price is without VAT, from a seller who charges it."""
    amount = f"{money(price, lang)} {currency}{net}"
    if lang == "sr":
        return (
            f"Ponuda [{ref}]",
            "Poštovani,\n\nhvala na upitu. Naša ponuda:\n"
            f"{_lines(items)}\n\nUkupna cena: {amount}\nRok isporuke: {lead_days} dana od porudžbine\n"
            f"Ponuda važi {VALID_DAYS} dana.\n\nSrdačan pozdrav,\n{sign}",
        )
    return (
        f"Quotation [{ref}]",
        "Dear customer,\n\nthank you for your request. Our offer:\n"
        f"{_lines(items)}\n\nTotal price: {amount}\nLead time: {lead_days} days from order\n"
        f"This offer is valid for {VALID_DAYS} days.\n\nKind regards,\n{sign}",
    )
