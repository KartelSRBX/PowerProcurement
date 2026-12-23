"""The quote PDF: figures, company details, and the copy kept of what was sent."""

import io

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.company import valid_pib
from app.config import Settings, get_settings, set_overrides
from app.db import Base, get_session
from app.main import app
from app.quotes.pdf import money, split_amount, totals
from app.runtime import store
from app.seed import seed

BASE = Settings(_env_file=None, smtp_host="mailpit", database_url="sqlite://")
PIB = "100000024"  # an invented number with a correct check digit
COMPANY = {
    "changed_by": "Nikita", "name": "Čelik i Šraf d.o.o.", "address": "Đorđa Žujovića 5, Beograd", "pib": PIB,
    "mb": "12345678", "account": "160-0000000000000-00", "email": "prodaja@celik.example", "vat_payer": True,
}  # fmt: skip


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = Session(engine)
    seed(session, BASE)
    outbox = []

    class SMTP:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg):
            outbox.append(msg)

    monkeypatch.setattr("app.mail.sender.smtplib.SMTP", SMTP)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: BASE.model_copy(update=store.stored(session, BASE))
    c = TestClient(app)
    c.outbox, c.session = outbox, session
    yield c
    app.dependency_overrides.clear()
    set_overrides({})
    session.close()


def make_quote(c, language="sr", priced=True):
    items = [
        {"description": "Čelična ploča 5 mm", "quantity": 3, "part_number": "PL-5"},
        {"description": "Šraf M8", "quantity": 1000},
    ]
    parsed = {
        "is_request": True, "language": language, "category": "other", "items": items, "confidence": 1,
        "customer_name": "Građevina Đurić",
    }  # fmt: skip
    body = {"sender": "kupac@example.com", "subject": "Upit", "parsed": parsed, "confirmed_by": "Nikita"}
    rid = c.post("/requests/manual", json=body).json()["id"]
    ids = [i["id"] for i in c.get(f"/requests/{rid}/items").json()]
    offer = {"supplier_id": 1, "total_price": 400, "currency": "EUR", "lead_time_days": 7}
    if priced:
        offer["lines"] = [{"item_id": ids[0], "unit_price": 100}, {"item_id": ids[1], "unit_price": 0.1}]
    oid = c.post(f"/requests/{rid}/offers", json=offer).json()["id"]
    q = {"offer_id": oid, "markup": 0.2, "currency": "RSD", "created_by": "Nikita"}
    return c.post(f"/requests/{rid}/quotes", json=q).json()


def text_of(pdf: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)


def test_split_adds_up_to_the_cent():
    for total, weights in [(100, [1, 1, 1]), (0.05, [3, 2, 9]), (56160.33, [300, 100]), (10, [1])]:
        parts = split_amount(total, weights)
        assert round(sum(parts), 2) == total and len(parts) == len(weights)


def test_money_and_totals():
    assert money(1234567.5, "sr") == "1.234.567,50" and money(1234.5, "en") == "1,234.50"
    assert totals(100.05, 20) == (100.05, 20.01, 120.06) and totals(99.99, None) == (99.99, 0, 99.99)


def test_pib_check_digit():
    assert valid_pib(PIB)
    assert not valid_pib("100000025") and not valid_pib("12345") and not valid_pib("10000002x")


def test_sent_quote_carries_the_pdf_and_the_copy_is_kept(client):
    assert client.put("/settings/company", json=COMPANY).status_code == 200
    q = make_quote(client)
    assert q["vat_rate"] == 20 and "(bez PDV-a)" in q["body"] and q["body"].endswith("Čelik i Šraf d.o.o.")
    text = text_of(client.get(f"/quotes/{q['id']}/pdf").content)
    net, vat, gross = totals(q["price"], 20)
    named = ["PONUDA", "Čelik i Šraf d.o.o.", "Đorđa Žujovića 5, Beograd", PIB, "Građevina Đurić", "Šraf M8"]
    for want in [*named, "PL-5", "PDV 20%", *(money(x, "sr") for x in (net, vat, gross))]:
        assert want in text, want
    sent = client.post(f"/quotes/{q['id']}/decision", json={"approve": True, "decided_by": "Nikita"})
    assert sent.json()["status"] == "sent"
    (part,) = client.outbox[-1].iter_attachments()
    assert part.get_filename() == f"Ponuda-PP-{q['request_id']:05d}-{q['id']}.pdf"
    client.put("/settings/company", json=COMPANY | {"name": "Drugo ime"})
    assert client.get(f"/quotes/{q['id']}/pdf").content == part.get_content()


def test_vat_rate_can_be_changed_on_a_draft(client):
    client.put("/settings/company", json=COMPANY)
    q = make_quote(client, language="en")
    assert client.patch(f"/quotes/{q['id']}", json={"vat_rate": 0}).json()["vat_rate"] == 0
    assert "VAT 0%" in text_of(client.get(f"/quotes/{q['id']}/pdf").content)
    assert client.patch(f"/quotes/{q['id']}", json={"body": "new text"}).json()["vat_rate"] == 0
    assert client.patch(f"/quotes/{q['id']}", json={"vat_rate": None}).json()["vat_rate"] is None
    text = text_of(client.get(f"/quotes/{q['id']}/pdf").content)
    assert "No VAT is charged" in text and "not registered" not in text  # a VAT payer, but not on this sale
    assert client.patch(f"/quotes/{q['id']}", json={"vat_rate": 120}).status_code == 422


def test_offer_without_item_prices_gives_a_total_only(client):
    client.put("/settings/company", json=COMPANY)
    q = make_quote(client, priced=False)
    text = text_of(client.get(f"/quotes/{q['id']}/pdf").content)
    assert "Cena/jed." not in text and money(q["price"], "sr") in text


def test_without_company_details_nothing_changes(client):
    q = make_quote(client)
    assert q["vat_rate"] is None and q["body"].endswith("PowerProcurement (demo)")
    answer = client.get(f"/quotes/{q['id']}/pdf")
    assert answer.status_code == 422 and "PIB" in answer.json()["detail"]
    client.post(f"/quotes/{q['id']}/decision", json={"approve": True, "decided_by": "Nikita"})
    assert list(client.outbox[-1].iter_attachments()) == []
    assert client.get(f"/quotes/{q['id']}/pdf").status_code == 404


def test_company_details_are_checked(client):
    for bad in ({"pib": "123456789"}, {"mb": "12"}, {"email": "nije adresa"}, {"changed_by": " "}):
        assert client.put("/settings/company", json=COMPANY | bad).status_code == 422, bad
    assert client.get("/settings").json()["company"]["name"] == ""


def test_test_letter_from_settings(client):
    ok = client.post("/settings/mail/test", json={"changed_by": "Nikita", "to": "ja@example.com"}).json()
    assert ok["ok"] and client.outbox[-1]["To"] == "ja@example.com"
    assert client.post("/settings/mail/test", json={"changed_by": "N", "to": "x"}).status_code == 422
    assert client.post("/settings/mail/test", json={"changed_by": "", "to": "a@b.rs"}).json()["ok"] is False
    assert "password" not in str(client.get("/settings").json()["mail"])
