from app.company import DEMO_SIGN
from app.money import money
from app.orders.document import OrderDoc, unit_price
from app.rfq.templates import fmt_qty


def _lines(doc: OrderDoc) -> str:
    out = []
    for i in doc.lines:
        code = f" ({i.part_number})" if i.part_number else ""
        price = f": {unit_price(i.unit_price, doc.lang)} {doc.currency}" if i.unit_price is not None else ""
        out.append(f"- {fmt_qty(i.quantity)} x {i.description}{code}{price}")
    return "\n".join(out)


def po_letter(doc: OrderDoc, attached: bool, sign: str = DEMO_SIGN) -> tuple[str, str]:
    amount = f"{money(doc.total, doc.lang)} {doc.currency}"
    terms = "\n".join(doc.terms())
    if doc.lang == "sr":
        files = "Narudžbenica je u prilogu, u PDF i Excel formatu.\n\n" if attached else ""
        return (
            f"Narudžbenica {doc.number} [{doc.ref}]",
            f"Poštovani ({doc.supplier}),\n\npotvrđujemo narudžbinu prema vašoj ponudi:\n{_lines(doc)}\n\n"
            f"Ukupno: {amount}\n{terms}\n\n{files}Srdačan pozdrav,\n{sign}",
        )
    files = "The purchase order is attached as PDF and Excel.\n\n" if attached else ""
    return (
        f"Purchase order {doc.number} [{doc.ref}]",
        f"Dear {doc.supplier},\n\nwe confirm our order based on your offer:\n{_lines(doc)}\n\n"
        f"Total: {amount}\n{terms}\n\n{files}Kind regards,\n{sign}",
    )


def invoice_request_letter(
    lang: str, supplier_name: str, ref: str, order_no: str = "", sign: str = DEMO_SIGN
) -> tuple[str, str]:
    order_no = order_no or ref
    if lang == "sr":
        return (
            f"Molba za fakturu [{ref}]",
            f"Poštovani ({supplier_name}),\n\nmolimo vas da nam pošaljete (profaktura) fakturu za "
            f"narudžbenicu {order_no}.\n\nSrdačan pozdrav,\n{sign}",
        )
    return (
        f"Invoice request [{ref}]",
        f"Dear {supplier_name},\n\nplease send us the (pro-forma) invoice for purchase order {order_no}.\n\n"
        f"Kind regards,\n{sign}",
    )
