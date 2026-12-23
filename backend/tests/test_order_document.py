"""The order to a supplier: the letter, the PDF, the Excel file, and the copies kept of what was sent."""

import io
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from app.models import Supplier
from app.orders.document import OrderDoc, OrderLine, unit_name, unit_price
from tests.test_quote_pdf import COMPANY, client, text_of  # noqa: F401

TODAY = date.today()
XLSX = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def ready(c, languages=("sr",), total=430, priced=(100, 0.125), terms=True, first="Čelična ploča 5 mm"):
    """A request whose customer accepted the quote; the supplier's offer has item prices and freight."""
    sup = c.session.get(Supplier, 1)
    sup.languages = list(languages)
    c.session.commit()
    items = [
        {"description": first, "quantity": 3, "part_number": "PL-5", "unit": "kom"},
        {"description": "Šraf M8", "quantity": 1000},
    ]
    parsed = {"is_request": True, "language": "sr", "category": "other", "items": items, "confidence": 1}
    body = {"sender": "kupac@example.com", "subject": "Upit", "parsed": parsed, "confirmed_by": "Nikita"}
    rid = c.post("/requests/manual", json=body).json()["id"]
    ids = [i["id"] for i in c.get(f"/requests/{rid}/items").json()]
    offer = {"supplier_id": 1, "total_price": total, "currency": "EUR", "lead_time_days": 7}
    if terms:
        offer |= {"incoterm": "FCA", "incoterm_place": "Musterstadt", "payment_days": 30}
    offer["lines"] = [{"item_id": i, "unit_price": p} for i, p in zip(ids, priced, strict=False)]
    oid = c.post(f"/requests/{rid}/offers", json=offer).json()["id"]
    q = {"offer_id": oid, "markup": 0.5, "currency": "EUR", "created_by": "Nikita"}
    qid = c.post(f"/requests/{rid}/quotes", json=q).json()["id"]
    c.post(f"/quotes/{qid}/decision", json={"approve": True, "decided_by": "Nikita"})
    c.post(f"/quotes/{qid}/outcome", json={"kind": "accepted", "confirmed_by": "Nikita"})
    return rid, oid


def order(c, rid):
    r = c.post(f"/requests/{rid}/orders", json={"approved_by": "Nikita"})
    assert r.status_code == 200, r.text
    return r.json()


def test_order_goes_out_with_pdf_and_excel_and_the_copies_are_kept(client):  # noqa: F811
    client.put("/settings/company", json=COMPANY)
    rid, _ = ready(client)
    draft = text_of(client.get(f"/requests/{rid}/order-preview").content)
    assert f"PO-{rid:05d} (nacrt)" in draft and client.get(f"/requests/{rid}/orders").json() == []
    po = order(client, rid)
    number = f"PO-{rid:05d}-{po['id']}"
    pdf, xlsx = client.outbox[-1].iter_attachments()
    assert (pdf.get_filename(), xlsx.get_filename()) == tuple(
        f"Narudzbenica-{number}.{k}" for k in ("pdf", "xlsx")
    )
    assert xlsx.get_content_subtype() == XLSX
    text = text_of(pdf.get_content())
    until = (TODAY + timedelta(days=7)).strftime("%d.%m.%Y.")
    for want in (
        "NARUDŽBENICA", number, "Čelik i Šraf d.o.o.", COMPANY["pib"], "PL-5", "3 kom",
        "100,00", "0,125", "125,00", "425,00 EUR", "Ostali troškovi po ponudi", "5,00 EUR", "430,00 EUR",
        "FCA Musterstadt", until, "30 dana",
    ):  # fmt: skip
        assert want in text, want
    assert COMPANY["account"] not in text
    client.put("/settings/company", json=COMPANY | {"name": "Drugo ime"})
    (listed,) = client.get(f"/requests/{rid}/orders").json()
    assert (listed["number"], listed["files"]) == (number, ["pdf", "xlsx"])
    for kind, part in (("pdf", pdf), ("xlsx", xlsx)):
        assert client.get(f"/orders/{po['id']}/document/{kind}").content == part.get_content()
    assert client.get(f"/orders/{po['id']}/document/docx").status_code == 422
    assert client.get("/orders/999/document/pdf").status_code == 404


def test_letter_says_what_is_ordered_and_on_which_terms(client):  # noqa: F811
    client.put("/settings/company", json=COMPANY)
    rid, _ = ready(client, languages=("en",))
    po = order(client, rid)
    msg = client.outbox[-1]
    body = msg.get_body().get_content()
    assert msg["Subject"] == f"Purchase order PO-{rid:05d}-{po['id']} [PP-{rid:05d}]" == po["letter_subject"]
    assert "- 3 x Čelična ploča 5 mm (PL-5): 100.00 EUR" in body and "- 1000 x Šraf M8: 0.125 EUR" in body
    assert "Total: 430.00 EUR" in body and "Delivery terms: FCA Musterstadt" in body and "attached" in body
    invoice = client.get(f"/orders/{po['id']}/invoice-draft").json()
    assert (
        f"purchase order PO-{rid:05d}-{po['id']}." in invoice["body"]
        and f"[PP-{rid:05d}]" in invoice["subject"]
    )


def test_excel_is_plain_enough_for_a_program(client):  # noqa: F811
    client.put("/settings/company", json=COMPANY)
    rid, oid = ready(client, total=427, first='=HYPERLINK("http://x")')
    lines = [
        {
            "description": '=HYPERLINK("http://x")',
            "quantity": 3,
            "unit_price": 100,
            "hs_code": "7208 51 20",
        },
        {"description": "Šraf M8", "quantity": 1000, "unit_price": 0.125},
    ]
    calc = {"currency": "EUR", "lines": lines, "saved_by": "Nikita"}
    assert client.put(f"/offers/{oid}/cost", json=calc).status_code == 200
    po = order(client, rid)
    ws = load_workbook(io.BytesIO(client.get(f"/orders/{po['id']}/document/xlsx").content)).active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    facts = {r[0]: r[1] for r in rows if r[0]}
    assert rows[0][0] == f"Narudžbenica br. PO-{rid:05d}-{po['id']}"
    assert facts["Kupac"] == COMPANY["name"] and facts["Valuta"] == "EUR"
    assert facts["Paritet"] == "FCA Musterstadt" and facts["Plaćanje"].startswith("30 dana")
    top = next(n for n, r in enumerate(rows) if r[0] == "Šifra")
    assert rows[top] == ["Šifra", "Opis", "Tarifni broj", "Količina", "JM", "Cena/jed.", "Iznos"]
    assert rows[top + 1] == ["PL-5", '=HYPERLINK("http://x")', "72085120", 3, "kom", 100, 300]
    assert ws.cell(top + 2, 2).data_type == "s"
    assert rows[top + 2] == [None, "Šraf M8", None, 1000, None, 0.125, 125]
    assert [(r[0], r[6]) for r in rows[top + 3 : top + 6]] == [
        ("Vrednost stavki", 425), ("Ostali troškovi po ponudi", 2), ("Ukupno", 427),
    ]  # fmt: skip


def test_what_the_offer_does_not_say_is_left_out(client):  # noqa: F811
    client.put("/settings/company", json=COMPANY)
    rid, _ = ready(client, priced=(), terms=False)
    order(client, rid)
    pdf, _ = client.outbox[-1].iter_attachments()
    text = text_of(pdf.get_content())
    assert "430,00 EUR" in text
    for absent in ("Cena/jed.", "Paritet", "Plaćanje", "Tarifni broj", "Vrednost stavki"):
        assert absent not in text, absent


def test_without_company_details_only_the_letter_goes(client):  # noqa: F811
    rid, _ = ready(client)
    assert client.get(f"/requests/{rid}/order-preview").status_code == 422
    po = order(client, rid)
    msg = client.outbox[-1]
    assert list(msg.iter_attachments()) == [] and "u prilogu" not in msg.get_content()
    assert "100,00 EUR" in msg.get_content() and "Paritet: FCA Musterstadt" in msg.get_content()
    assert client.get(f"/requests/{rid}/orders").json()[0]["files"] == []
    assert client.get(f"/orders/{po['id']}/document/pdf").status_code == 404


def test_preview_needs_a_sent_quote(client):  # noqa: F811
    client.put("/settings/company", json=COMPANY)
    assert client.get("/requests/1/order-preview").status_code == 409


@pytest.mark.parametrize(
    "total,want",
    [
        (300, [("total", 300)]),
        (300.3, [("items", 300), ("rounding", 0.3), ("total", 300.3)]),
        (280, [("items", 300), ("discount", -20), ("total", 280)]),
    ],
)
def test_difference_to_the_offer_total_is_named(total, want):
    line = OrderLine("Ploča", None, 3, None, 100)
    doc = OrderDoc("sr", "PO", "PP", TODAY, "S", "s@x", "DE", [line], "EUR", total, None, 7, None, None)
    assert doc.sums() == want


def test_unit_price_keeps_the_suppliers_decimals():
    assert [unit_price(x, "en") for x in (3, 0.11, 0.125, 0.0043)] == ["3.00", "0.11", "0.125", "0.0043"]


@pytest.mark.parametrize(
    "unit, lang, want",
    [
        ("kom", "en", "pcs"),
        ("Kom.", "en", "pcs"),
        ("džak", "en", "bag"),
        ("kg", "en", "kg"),
        ("kom", "sr", "kom"),
        ("pcs", "sr", "kom"),
        ("šleper", "en", "šleper"),
        (None, "en", None),
    ],
)
def test_units_are_in_the_language_of_the_order(unit, lang, want):
    assert unit_name(unit, lang) == want
