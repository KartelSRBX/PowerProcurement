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


@pytest.mark.parametrize(
    "goods, fresh",
    [
        ("sveže pileće meso", True),
        ("svež hleb i pecivo", True),
        ("sveža jaja, voće i povrće", True),
        ("mleko i jogurt", True),
        ("свеже пилеће месо", True),
        ("mleko u prahu i kafu", False),
        ("trajno mleko", False),
        ("mleko za telo i šampone", False),
        ("konzerviranu robu za sveže renovirano mesto prodaje", False),
        ("ulje, šećer i brašno Mlekare Šabac", False),
    ],
)
def test_fresh_food_by_its_plain_name(client, goods, fresh):  # noqa: F811
    want = [("payment_over_law", "yellow", "45 days for perishable food")] if fresh else []
    assert found(client, 45, goods) == want


def test_a_term_written_apart_and_a_secured_term(client):  # noqa: F811
    def terms(sentence, goods=DRY):
        return found(client, 30, goods, sentence)

    red = [("payment_over_law", "red", "75 days")]
    assert terms("Plaćanje odloženo, valuta 75 dana.") == red
    assert terms("Roba se vozi kamionom. Valuta plaćanja je sedamdeset pet dana.") == red
    guarantee = "Rok plaćanja je 90 dana uz bankarsku garanciju."
    assert terms(guarantee) == [("payment_over_law", "yellow", "90 days with a bank guarantee")]
    assert terms(guarantee.replace("uz bankarsku garanciju", "bez bankarske garancije"))[0][1] == "red"
    parts = "Rok plaćanja je 90 dana, u tri jednake rate."
    assert terms(parts) == [("payment_over_law", "yellow", "90 days in instalments")]
    assert terms(parts.replace("90", "120")) == [("payment_over_law", "red", "120 days")]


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


@pytest.mark.parametrize(
    "sentence, extra",
    [
        ("Kupac može otkazati porudžbinu najkasnije sedam dana pre isporuke.", "7 days before delivery"),
        ("Kupac može otkazati porudžbinu 48 sati pre isporuke.", "48 hours before delivery"),
        (
            "Kupac može, uz obaveštenje prodavca, otkazati porudžbinu 5 dana pre isporuke.",
            "5 days before delivery",
        ),
        ("Ako prodavac kasni, porudžbinu može otkazati kupac 5 dana pre isporuke.", "5 days before delivery"),
        (
            "Otkazivanje porudžbine od strane kupca moguće je dvadeset pet dana ranije.",
            "25 days before delivery",
        ),
        ("Kupac može otkazati porudžbinu uz otkazni rok od 10 dana.", "10 days before delivery"),
        ("Kupac može otkazati porudžbinu trideset pet dana pre isporuke.", None),
        ("Ako kupac ne plati u roku od 15 dana, prodavac može otkazati porudžbinu.", None),
        ("Ako kupac ne plati u roku od 15 dana, prodavac može otkazati porudžbinu bez roka.", None),
        ("Otkazivanje porudžbine od strane prodavca moguće je 5 dana pre isporuke.", None),
        ("Kupac može otkazati porudžbinu ako prodavac kasni duže od 5 dana.", None),
        ("The Buyer may cancel an order seven days before delivery.", "7 days before delivery"),
        ("The Supplier may cancel an order 5 days before delivery to the Buyer.", None),
        (
            "The Buyer may, by notice to the Supplier, cancel an order 24 hours before delivery.",
            "24 hours before delivery",
        ),
    ],
)
def test_who_cancels_and_how_late(client, sentence, extra):  # noqa: F811
    want = [("perishable_cancel", "yellow", extra)] if extra else []
    assert found(client, 30, FRESH, sentence) == want
