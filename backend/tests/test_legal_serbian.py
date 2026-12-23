"""The contract check on Serbian contracts: the planted problems are found, a sound contract stays quiet, the
script does not matter, and a language the rules cannot read is said out loud."""

import re

import pytest

from app.legal import analysis, serbian
from tests.test_legal import FIX
from tests.test_pipeline_e2e import client  # noqa: F401

BUY = (FIX / "nabavka_kupac.txt").read_text()
SELL = (FIX / "prodaja_prodavac.txt").read_text()

_CYR = [
    ("lj", "љ"),
    ("nj", "њ"),
    ("dž", "џ"),
    *zip("abvgdđežzijklmnoprstćufhcčš", "абвгдђежзијклмнопрстћуфхцчш", strict=True),
]


def cyrillic(text: str) -> str:
    def word(m: re.Match) -> str:
        w = m.group(0)
        if w in ("FOB", "Incoterms"):  # stay Latin in Cyrillic contracts too
            return w
        for lat, cyr in _CYR:
            w = w.replace(lat, cyr).replace(lat.capitalize(), cyr.upper()).replace(lat.upper(), cyr.upper())
        return w

    return re.sub(r"[^\W\d_]+", word, text)


def bare(text: str) -> str:
    """As typed without Serbian letters."""
    return text.translate(str.maketrans("čćžšČĆŽŠ", "cczsCCZS")).replace("đ", "dj").replace("Đ", "Dj")


def review(c, text, role):
    r = c.post("/legal/contracts", json={"by": "kartel", "title": "T", "role": role, "text": text})
    assert r.status_code == 200, r.text
    return r.json()


def found(view):
    return {(f["rule_key"], f["severity"]) for f in view["findings"]}


PLANTED = {
    ("payment_short", "yellow"),
    ("advance_payment", "red"),
    ("penalty_rate_high", "red"),
    ("penalty_uncapped", "yellow"),
    ("liability_supplier_cap_low", "yellow"),
    ("liability_consequential", "yellow"),
    ("liability_gross_negligence", "yellow"),
    ("warranty_short", "yellow"),
    ("claims_period_short", "yellow"),
    ("deemed_acceptance_short", "yellow"),
    ("auto_renewal", "yellow"),
    ("unilateral_change", "red"),
    ("termination_one_sided", "yellow"),
    ("assignment_one_sided", "yellow"),
    ("incoterms_place_missing", "yellow"),
    ("incoterms_version", "yellow"),
    ("incoterms_mode", "yellow"),
    ("delivery_date_vague", "yellow"),
    ("data_processing_missing", "yellow"),
    ("embargo_mention", "red"),
}


@pytest.mark.parametrize("write", [str, cyrillic, bare], ids=["latin", "cyrillic", "without-diacritics"])
def test_the_planted_problems_are_found_in_every_script_and_quoted_as_written(client, write):  # noqa: F811
    text = write(BUY)
    v = review(client, text, "buy")
    assert PLANTED <= found(v), PLANTED - found(v)
    assert all(f["quote"] in text for f in v["findings"])
    assert v["summary"] | {"incoterms": None} == {
        "payment_days": 15,
        "law": "Serbia",
        "forum": "courts: Beograd",
        "incoterms": None,
        "warranty_months": 6,
        "auto_renewal": True,
        "cisg_excluded": False,
    }
    # what is there is not reported as missing
    missing = {"governing_law_missing", "jurisdiction_missing", "warranty_missing", "payment_missing"}
    assert not missing & {f["rule_key"] for f in v["findings"]}
    assert len(v["clauses"]) == 12 and v["clauses"][2]["clause_type"] == "payment"


@pytest.mark.parametrize("write", [str, cyrillic, bare], ids=["latin", "cyrillic", "without-diacritics"])
def test_a_sound_contract_gets_only_what_is_in_it(client, write):  # noqa: F811
    v = review(client, write(SELL), "sell")
    assert found(v) == {("payment_long", "yellow"), ("cisg_status", "info")}
    assert v["summary"]["forum"] == "courts: Novi Sad" and v["summary"]["payment_days"] == 90


def one(text):
    [c] = [
        c
        for c in analysis.analyse("Ugovor je zaključen i na snazi je od danas.\n\n" + text)
        if c.position > 1
    ]
    return c.facts


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("Kupac plaća fakturu u roku od 45 dana.", "payment_days", 45),
        ("Plaćanje se vrši odloženo, 60 dana od prijema računa.", "payment_days", 60),
        ("Cena se plaća sa odlogom od trideset (30) dana.", "payment_days", 30),
        ("Kupac plaća 30% avansa, ostatak po isporuci.", "advance_pct", 30),
        ("Ugovorna kazna iznosi 0,5% dnevno, bez ograničenja.", "rate", {"pct": 0.5, "unit": "day"}),
        ("Ugovorna kazna je 2‰ za svaki dan zakašnjenja.", "rate", {"pct": 0.2, "unit": "day"}),
        ("Garantni rok je dve godine.", "warranty_months", 24),
        ("Ugovor se otkazuje uz otkazni rok od 3 meseca.", "renewal_notice_days", 90),
        ("Merodavno pravo je pravo Republike Mađarske.", "law", "Hungary"),
        ("Primenjuje se nemačko pravo.", "law", "Germany"),
        ("Primenjuje se pravo Republike Srpske.", "law", "Republika Srpska (Bosnia and Herzegovina)"),
        ("Vlasništvo prelazi na Kupca tek nakon isplate cene.", "retention_of_title", True),
    ],
)
def test_facts_in_the_wording_contracts_use(text, kind, value):
    assert [f["value"] for f in one(text)[kind]] == [value]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Prodavac isporučuje robu u roku od 10 dana od uplate, a račun izdaje uz robu.", "payment_days"),
        ("Roba se plaća bez avansa.", "advance_pct"),
        ("Kupac ima pravo da odbije robu iz Srbije.", "law"),
    ],
)
def test_what_only_looks_like_a_fact_is_left_alone(text, kind):
    assert kind not in one(text)


def test_a_right_given_to_both_sides_or_denied_is_no_risk(client):  # noqa: F811
    text = SELL + (
        "\nČlan 11.\nObe ugovorne strane mogu raskinuti ugovor u svakom trenutku bez navođenja razloga. "
        "Kupac ne može jednostrano menjati cene ili uslove."
    )
    keys = {f["rule_key"] for f in review(client, text, "sell")["findings"]}
    assert not keys & {"termination_one_sided", "assignment_one_sided", "unilateral_change"}


def test_a_language_the_rules_cannot_read_is_a_red_remark_not_silence(client):  # noqa: F811
    text = (
        "Kaufvertrag zwischen der Muster GmbH und der Beispiel AG. Der Käufer zahlt den Kaufpreis innerhalb "
        "von 90 Tagen nach Erhalt der Rechnung. Es gilt deutsches Recht. Gerichtsstand ist München."
    )
    v = review(client, text, "buy")
    assert found(v) == {("language", "red")} and v["score"] == 10
    fid = v["findings"][0]["id"]
    client.post(f"/legal/findings/{fid}/decision", json={"state": "accepted", "by": "kartel"})
    again = client.post(f"/legal/contracts/{v['id']}/analyse", json={"by": "kartel"}).json()
    assert [f["state"] for f in again["findings"]] == ["accepted"]


def test_folding_keeps_every_position():
    text = "Љубав, њива, Џак, Đak, İstanbul ẞ ĆEVAP"
    assert len(serbian.fold(text)) == len(text)
    assert serbian.fold("Чланови") == "clanovi" == serbian.fold("Članovi")


def test_a_two_language_contract_is_read_in_both():
    text = BUY + "\n\n" + (FIX / "supply_buy.txt").read_text()
    assert analysis.languages(text) == ["en", "sr"]
    laws = [f["value"] for c in analysis.analyse(text) for f in c.facts.get("law", [])]
    assert "Serbia" in laws and any("China" in x for x in laws)


REPORTED = """UGOVOR

Član 1.
Rok plaćanja je 90 dana. Kupac plaća 100% avansno.

Član 2.
U slučaju kašnjenja Prodavac plaća kaznu od 0,5% dnevno, bez ograničenja.

Član 3.
Primenjuje se pravo Republike Srbije, a nadležan je Privredni sud u Beogradu.

Član 4.
Viša sila oslobađa strane odgovornosti.

Član 5.
Ugovor se automatski produžava.
"""


def test_the_contract_from_the_fault_report(client):  # noqa: F811
    v = review(client, REPORTED, "sell")
    keys = {f["rule_key"] for f in v["findings"]}
    assert {"payment_long", "auto_renewal"} <= keys and len(v["clauses"]) == 5
    absent = {"payment_missing", "governing_law_missing", "jurisdiction_missing", "force_majeure_missing"}
    assert not keys & absent
