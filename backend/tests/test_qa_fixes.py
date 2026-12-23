"""Faults found by checking the running app: each test is the way the fault was reproduced."""

from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.assist import files
from app.config import get_settings
from app.crm.service import parse_price_csv
from app.main import app
from app.models import CustomerQuote, Offer, PurchaseOrder, Rfq, Supplier, SupplierInvoice
from app.pipeline.service import recover_interrupted
from tests.test_comparison import _offer, _setup
from tests.test_files_orders import make_xlsx
from tests.test_pipeline_e2e import SETTINGS, client  # noqa: F401
from tests.test_second_person import _accepted, _confirm, _order, _rules, c  # noqa: F401

TOMORROW = date.today() + timedelta(days=1)


# ---- supplier invoice in a currency without a rate ----


def test_an_invoice_in_an_unknown_currency_is_refused_and_leaves_nothing_behind(client):  # noqa: F811
    rid, _ = _accepted(client)
    po = _order(client, rid).json()
    body = {
        "entered_by": "kartel",
        "number": "INV-1",
        "invoice_date": date.today().isoformat(),
        "currency": "GBP",
        "total_net": 100,
    }
    assert client.put(f"/orders/{po['id']}/supplier-invoice", json=body).status_code == 422
    assert client.session.query(SupplierInvoice).count() == 0
    assert client.get("/summary/today").status_code == 200
    assert client.get("/supplier-invoices/mismatches").status_code == 200


# ---- what changed between the quote and the order ----


def test_no_order_goes_to_a_supplier_marked_sanctioned_after_the_quote(client):  # noqa: F811
    rid, sid = _accepted(client)
    client.session.get(Supplier, sid).sanctioned = True
    client.session.commit()
    r = _order(client, rid)
    assert r.status_code == 409 and "sanctioned" in r.json()["detail"]
    assert client.session.query(PurchaseOrder).count() == 0


def _expire(c, rid):  # noqa: F811
    offer = c.session.query(Offer).filter(Offer.request_id == rid).first()
    offer.valid_until = date.today() - timedelta(days=1)
    c.session.commit()


def test_an_expired_offer_is_ordered_only_when_a_person_says_it_still_holds(client):  # noqa: F811
    rid, _ = _accepted(client)
    _expire(client, rid)
    r = _order(client, rid)
    assert r.status_code == 409 and "expired" in r.json()["detail"]
    r = client.post(f"/requests/{rid}/orders", json={"approved_by": "anna", "accept_expired": True})
    assert r.status_code == 200, r.text


def test_the_second_person_does_not_have_to_repeat_that_the_offer_holds(c):  # noqa: F811
    rid, _ = _accepted(c)
    _rules(c, new_supplier=True)
    _expire(c, rid)
    r = c.post(f"/requests/{rid}/orders", json={"approved_by": "anna", "accept_expired": True})
    assert r.status_code == 202
    assert _confirm(c, rid).status_code == 200


def test_an_order_waiting_for_the_second_person_stops_when_the_offer_expires_meanwhile(c):  # noqa: F811
    rid, _ = _accepted(c)
    _rules(c, new_supplier=True)
    assert _order(c, rid).status_code == 202
    _expire(c, rid)
    r = _confirm(c, rid)
    assert r.status_code == 409 and "expired" in r.json()["detail"]


# ---- a cancelled order ----


def test_after_a_cancelled_order_a_new_one_can_be_placed_but_never_two_at_once(client):  # noqa: F811
    rid, _ = _accepted(client)
    first = _order(client, rid).json()
    assert _order(client, rid).status_code == 409
    client.put(
        f"/orders/{first['id']}/delivery",
        json={"changed_by": "anna", "status": "cancelled", "reason": "factory closed"},
    )
    assert client.get(f"/requests/{rid}/pipeline").json()["stage"] != "ordered"
    second = _order(client, rid)
    assert second.status_code == 200 and second.json()["id"] != first["id"]
    assert client.get(f"/requests/{rid}/pipeline").json()["stage"] == "ordered"
    assert _order(client, rid).status_code == 409
    row = client.session.get(PurchaseOrder, first["id"])
    twin = {k: getattr(row, k) for k in ("request_id", "offer_id", "supplier_id", "total_eur")}
    client.session.add(PurchaseOrder(**twin, budget_checks={}, approved_by="x"))
    with pytest.raises(IntegrityError):  # the database refuses it as well
        client.session.commit()
    client.session.rollback()


# ---- numbers of an offer ----


@pytest.mark.parametrize("bad", [{"total_price": -5}, {"total_price": 0}, {"lead_time_days": -3}])
def test_an_offer_with_impossible_numbers_is_refused(client, bad):  # noqa: F811
    rid, sids, _ = _setup(client)
    body = {"supplier_id": sids[0], "total_price": 100, "currency": "EUR", "lead_time_days": 5} | bad
    assert client.post(f"/requests/{rid}/offers", json=body).status_code == 409
    assert client.session.query(Offer).count() == 0


def test_item_prices_that_do_not_add_up_to_the_total_are_pointed_out(client):  # noqa: F811
    rid, sids, items = _setup(client)
    good = _offer(client, rid, sids[0], [10, 20])
    lines = [{"item_id": i["id"], "unit_price": 2500} for i in items]
    client.post(
        f"/requests/{rid}/offers",
        json={
            "supplier_id": sids[1],
            "total_price": 10,
            "currency": "EUR",
            "lead_time_days": 5,
            "lines": lines,
        },
    )
    ranked = {r["offer_id"]: r["term_flags"] for r in client.post(f"/requests/{rid}/score", json={}).json()}
    assert not any("add up" in f for f in ranked.pop(good["id"]))
    [other] = ranked.values()
    assert any("add up to" in f and "10.00" in f for f in other)


# ---- a letter caught by a stop while it was being sent ----


def test_a_letter_caught_by_a_stop_comes_back_with_a_warning(client):  # noqa: F811
    rid, _ = _accepted(client)
    quote = client.session.query(CustomerQuote).one()
    quote.status = "sending"
    client.session.commit()
    assert (
        client.post(f"/quotes/{quote.id}/decision", json={"approve": True, "decided_by": "anna"}).status_code
        == 409
    )
    assert recover_interrupted(client.session) == 1 and recover_interrupted(client.session) == 0
    [row] = [a for a in client.get("/approvals").json() if a["key"] == f"quote:{quote.id}"]
    assert any("stopped while sending" in w for w in row["warnings"])
    r = client.post(f"/quotes/{quote.id}/decision", json={"approve": True, "decided_by": "anna"})
    assert r.status_code == 200
    assert client.session.query(Rfq).filter(Rfq.status == "sending").count() == 0


# ---- numbers in files ----


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (12345.67, "12345.67"),
        (1234567.89, "1234567.89"),
        (125000.5, "125000.5"),
        (0.00001, "0.00001"),
        (0.1 + 0.2, "0.3"),
        (5000000.0, "5000000"),
        (12, "12"),
    ],
)
def test_a_price_in_excel_keeps_every_digit(value, text):
    assert files._cell(value) == text


def test_the_excel_reader_still_reads_a_sheet():
    assert "STM32F407VGT6" in files.extract_text("offer.xlsx", make_xlsx())


def _prices(*prices, moq="1"):
    head = "keyword;description;unit_price;currency;moq;lead_time_days;valid_until\n"
    rows = "".join(f"k{n};d;{p};EUR;{moq};5;{TOMORROW}\n" for n, p in enumerate(prices))
    return [r["data"].get("unit_price") if r["ok"] else r["errors"] for r in parse_price_csv(head + rows)]


def test_serbian_and_english_prices_are_read_as_written():
    assert _prices("1.234,50", "12.500", "3,2") == [1234.5, 12500, 3.2]
    assert _prices("1,234.50", "12.500", "12,500") == [1234.5, 12.5, 12500]
    assert _prices("0.125", "7") == [0.125, 7]
    assert _prices("1.234.567", "1 234,5") == [1234567, 1234.5]


def test_a_price_that_can_be_read_two_ways_is_never_guessed():
    [errors] = _prices("12.500")
    assert "two ways" in errors[0]
    [_, errors, _] = _prices("12,5", "12.500", "3.25")  # the file itself mixes both
    assert "two ways" in errors[0]


@pytest.mark.parametrize("bad", ["1.23.4", "12,5,0", "1,2.3,4", "nan", "inf", "abc", "-5"])
def test_a_price_that_is_no_number_is_an_error(bad):
    assert isinstance(_prices(bad)[0], list)


def test_a_minimum_order_with_a_thousands_separator_is_a_thousand():
    head = "keyword;description;unit_price;currency;moq;lead_time_days;valid_until\n"
    [a, b] = parse_price_csv(head + f"k;d;1,5;EUR;1.000;5;{TOMORROW}\nk2;d;1,5;EUR;2,5;5;{TOMORROW}\n")
    assert a["ok"] and a["data"]["moq"] == 1000
    assert not b["ok"] and "MOQ" in b["errors"][0]


# ---- a company's own installation ----


def test_made_up_data_cannot_be_loaded_where_demo_data_is_off(client):  # noqa: F811
    rid, _, _ = _setup(client)
    app.dependency_overrides[get_settings] = lambda: SETTINGS.model_copy(update={"demo_data": False})
    for path in ("/mail/demo-load", "/analytics/demo-history", f"/requests/{rid}/offers/simulate"):
        assert client.post(path, json={}).status_code == 403, path
    assert client.session.query(Offer).count() == 0


def test_a_new_installation_with_sign_in_on_lets_the_first_person_make_the_administrator(client):  # noqa: F811
    app.dependency_overrides[get_settings] = lambda: SETTINGS.model_copy(update={"auth_enabled": 1})
    assert client.get("/requests").status_code == 401
    state = client.get("/auth/state").json()
    assert state["enabled"] and state["users_exist"] is False
    first = {"name": "Anna Admin", "password": "correct horse battery", "roles": ["admin"]}
    assert client.post("/auth/bootstrap", json=first).status_code == 200
    assert client.get("/requests").status_code == 200
    client.cookies.clear()
    assert client.post("/auth/bootstrap", json=first | {"name": "Eve Second"}).status_code == 409


# ---- items after the customer has agreed, and the letters shown in Mail ----


def test_items_cannot_change_once_suppliers_or_the_customer_have_seen_them(client):  # noqa: F811
    rid, _ = _accepted(client)
    row = next(r for r in client.get("/requests").json() if r["id"] == rid)
    other = row["parsed"] | {"items": [row["parsed"]["items"][0] | {"quantity": 9999}]}
    r = client.post(f"/requests/{rid}/confirm", json={"confirmed_by": "kartel", "corrected": other})
    assert r.status_code == 409 and "create a new request" in r.json()["detail"]
    assert next(r for r in client.get("/requests").json() if r["id"] == rid)["parsed"] == row["parsed"]
    # the same items again are fine, and the offers still point at them
    same = client.post(f"/requests/{rid}/confirm", json={"confirmed_by": "k", "corrected": row["parsed"]})
    assert same.status_code == 200 and _order(client, rid).status_code == 200


def test_mail_shows_the_order_and_invoice_letters_as_they_were_sent(client):  # noqa: F811
    rid, _ = _accepted(client)
    po = _order(client, rid).json()
    client.post(
        f"/orders/{po['id']}/invoice-request",
        json={"approved_by": "kartel", "subject": "Molimo fakturu", "body": "Pošaljite fakturu."},
    )
    sent = {m["key"]: m for m in client.get("/mail").json()}
    order, invoice = sent[f"po:{po['id']}"], sent[f"invoice:{po['id']}"]
    row = client.session.get(PurchaseOrder, po["id"])
    assert order["subject"] == row.letter_subject and f"PP-{rid:05d}" in order["subject"] + order["body"]
    assert "Approved by" not in order["body"]
    assert (invoice["subject"], invoice["body"]) == ("Molimo fakturu", "Pošaljite fakturu.")
