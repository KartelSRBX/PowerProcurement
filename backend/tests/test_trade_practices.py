"""The Serbian law on trade practices: who still needs a written contract, and payment terms."""

from datetime import date

import pytest

from app.models import Supplier
from app.pipeline import summary
from app.suppliers import written_contracts as wc
from tests.test_pipeline_e2e import client  # noqa: F401
from tests.test_quote_pdf import BASE

SIGNED = date(2026, 6, 1)


def sup(covered=True, signed=None, ends=None):
    return Supplier(name="X", trade_law_covered=covered, contract_signed_on=signed, contract_ends_on=ends)


@pytest.mark.parametrize(
    "s,today,want",
    [
        (sup(None), date(2027, 2, 1), "not_set"),
        (sup(False), date(2027, 5, 1), "not_covered"),
        (sup(), date(2026, 12, 23), "due"),
        (sup(), date(2027, 3, 31), "due"),
        (sup(), date(2027, 4, 1), "overdue"),
        (sup(signed=SIGNED), date(2027, 4, 1), "signed"),
        (sup(signed=SIGNED, ends=date(2026, 12, 31)), date(2026, 12, 23), "due"),  # it does not reach 2027
        (sup(signed=SIGNED, ends=date(2027, 2, 15)), date(2027, 2, 15), "signed"),
        (sup(signed=SIGNED, ends=date(2027, 2, 15)), date(2027, 2, 16), "due"),
        (sup(signed=SIGNED, ends=date(2027, 12, 31)), date(2028, 1, 1), "due"),
    ],
)
def test_state_of_a_supplier(s, today, want):
    assert wc.state(s, today) == want


def test_deadline_starts_in_2027():
    assert wc.deadline(date(2026, 1, 5)) == wc.deadline(date(2027, 12, 1)) == date(2027, 3, 31)
    assert wc.deadline(date(2028, 1, 1)) == date(2028, 3, 31)


def test_a_person_marks_the_supplier_and_the_list_and_today_follow(client):  # noqa: F811
    c = client
    ids = [s["id"] for s in c.get("/suppliers").json()[:2]]
    for i in ids:
        r = c.put(f"/suppliers/{i}/written-contract", json={"covered": True, "changed_by": "Ana"})
        assert r.status_code == 200 and r.json()["covered"] is True
    signed = {"covered": True, "signed_on": "2026-06-01", "changed_by": "Ana"}
    assert c.put(f"/suppliers/{ids[1]}/written-contract", json=signed).json()["state"] == "signed"
    d = c.get("/suppliers/written-contracts").json()
    assert d["counts"]["signed"] == 1 and len(d["items"]) == 2 and d["counts"]["not_set"] > 0
    assert c.get(f"/suppliers/{ids[1]}").json()["written_contract"]["signed_on"] == "2026-06-01"

    def section(today):
        found = summary.daily(c.session, BASE, today)["sections"]
        return next(s for s in found if s["key"] == "written_contracts")

    assert section(date(2027, 1, 31))["count"] == section(date(2026, 3, 1))["count"] == 0
    (line,) = section(date(2027, 2, 1))["items"]
    assert "due by 2027-03-31 (in 58 day(s))" in line["text"] and line["tone"] == "warn"
    (line,) = section(date(2027, 4, 1))["items"]
    assert "it was due by 2027-03-31" in line["text"] and line["tone"] == "bad"


def test_wrong_dates_are_refused(client):  # noqa: F811
    url = f"/suppliers/{client.get('/suppliers').json()[0]['id']}/written-contract"
    for bad in (
        {"signed_on": "2999-01-01"},
        {"ends_on": "2027-01-01"},
        {"signed_on": "2026-06-01", "ends_on": "2026-05-01"},
    ):
        assert client.put(url, json={"covered": True, "changed_by": "Ana"} | bad).status_code == 422, bad
    assert client.put(url, json={"covered": True, "changed_by": " "}).status_code == 409
    assert client.put("/suppliers/9999/written-contract", json={"changed_by": "Ana"}).status_code == 404


CONTRACT = """UGOVOR O KUPOPRODAJI

Član 1. Predmet ugovora
Prodavac se obavezuje da isporučuje, a kupac da preuzima {goods} prema porudžbinama kupca.

Član 2. Plaćanje
Kupac je dužan da plati robu u roku od {days} dana od dana prijema fakture.

Član 3. Otkazivanje porudžbine
{cancel}

Član 4. Merodavno pravo
Na ovaj ugovor primenjuje se pravo {law}.
"""
FRESH, DRY = "sveže meso i mlečne proizvode", "konzerviranu robu"


PLAIN = "Porudžbina se potvrđuje pisanim putem."


def found(c, days, goods=DRY, cancel=PLAIN, law="Republike Srbije", role="buy"):
    text = CONTRACT.format(days=days, goods=goods, cancel=cancel, law=law)
    body = {"title": "t", "counterparty": "x", "role": role, "text": text, "by": "Ana"}
    r = c.post("/legal/contracts", json=body)
    assert r.status_code == 200, r.text
    keys = ("payment_over_law", "perishable_cancel")
    return [
        (f["rule_key"], f["severity"], f["title"].partition(": ")[2])
        for f in r.json()["findings"]
        if f["rule_key"] in keys
    ]


def test_payment_terms_against_the_law(client):  # noqa: F811
    c = client
    assert found(c, 60) == found(c, 30, FRESH) == []
    assert found(c, 75) == [("payment_over_law", "red", "75 days")]
    assert found(c, 45, FRESH) == [("payment_over_law", "yellow", "45 days for perishable food")]
    assert found(c, 90, FRESH) == [("payment_over_law", "red", "90 days")]
    assert found(c, 90, law="Savezne Republike Nemačke") == []
    assert found(c, 75, role="sell") == []


def test_late_cancellation_of_fresh_food(client):  # noqa: F811
    c = client
    late = "Kupac može otkazati porudžbinu najkasnije 5 dana pre isporuke."
    assert found(c, 30, FRESH, late) == [("perishable_cancel", "yellow", "5 days before delivery")]
    assert found(c, 30, DRY, late) == []
    assert found(c, 30, FRESH, late.replace("5 dana", "30 dana")) == []
    free = "Kupac može u svakom trenutku otkazati porudžbinu."
    assert found(c, 30, FRESH, free) == [("perishable_cancel", "yellow", "at any time")]
    seller = "Prodavac može otkazati porudžbinu najkasnije 5 dana pre isporuke."
    assert found(c, 30, FRESH, seller) == []
