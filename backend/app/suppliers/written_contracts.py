"""Which suppliers still need a written contract under the Serbian law on trade practices (Zakon o trgovačkim
praksama za određene vrste proizvoda, Sl. glasnik RS 35/2026). Article 3 asks for the contract between a buyer
and a supplier of food, household chemicals, paper goods, cosmetics, diapers and the like in writing by
31 March of the current year; under article 61 that duty applies from 1 January 2027.

A person says which suppliers the law covers and records the contract. The app only counts days. It is a
reminder, not legal advice."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Supplier
from app.suppliers.profile import _audit, _need_person

APPLIES_FROM = date(2027, 1, 1)
REMIND_FROM = (2, 1)  # month and day: two months before the deadline


def deadline(today: date) -> date:
    return date(max(today.year, APPLIES_FROM.year), 3, 31)


def state(sup: Supplier, today: date) -> str:
    """not_set | not_covered | signed | due | overdue. A contract counts when it has not ended by today, nor
    before the year of the deadline begins."""
    if sup.trade_law_covered is None:
        return "not_set"
    if not sup.trade_law_covered:
        return "not_covered"
    by = deadline(today)
    needed = max(today, date(by.year, 1, 1))
    if sup.contract_signed_on and (sup.contract_ends_on is None or sup.contract_ends_on >= needed):
        return "signed"
    return "overdue" if today > by else "due"


def view(sup: Supplier, today: date | None = None) -> dict:
    today = today or date.today()
    by = deadline(today)
    return {
        "supplier_id": sup.id,
        "name": sup.name,
        "country": sup.country,
        "covered": sup.trade_law_covered,
        "signed_on": sup.contract_signed_on.isoformat() if sup.contract_signed_on else None,
        "ends_on": sup.contract_ends_on.isoformat() if sup.contract_ends_on else None,
        "state": state(sup, today),
        "deadline": by.isoformat(),
        "days_left": (by - today).days,
    }


def listing(session: Session, today: date | None = None) -> dict:
    today = today or date.today()
    rows = [view(s, today) for s in session.scalars(select(Supplier).order_by(Supplier.name))]
    order = {"overdue": 0, "due": 1, "signed": 2}
    return {
        "deadline": deadline(today).isoformat(),
        "days_left": (deadline(today) - today).days,
        "counts": {
            k: sum(r["state"] == k for r in rows)
            for k in ("overdue", "due", "signed", "not_covered", "not_set")
        },
        "items": sorted((r for r in rows if r["state"] in order), key=lambda r: order[r["state"]]),
    }


def to_remind(session: Session, today: date) -> list[dict]:
    """The suppliers without a contract, from 1 February until they have one."""
    if today < max(APPLIES_FROM, date(today.year, *REMIND_FROM)):
        return []
    return [r for r in listing(session, today)["items"] if r["state"] != "signed"]


def record(
    session: Session,
    supplier_id: int,
    covered: bool | None,
    signed_on: date | None,
    ends_on: date | None,
    changed_by: str,
) -> dict:
    by = _need_person(changed_by)
    sup = session.get(Supplier, supplier_id)
    if sup is None:
        raise LookupError("supplier not found")
    if signed_on and signed_on > date.today():
        raise ValueError("the contract cannot be signed in the future")
    if ends_on and not signed_on:
        raise ValueError("enter the day the contract was signed")
    if ends_on and ends_on < signed_on:
        raise ValueError("the contract cannot end before it was signed")
    sup.trade_law_covered, sup.contract_signed_on, sup.contract_ends_on = covered, signed_on, ends_on
    _audit(
        session,
        by,
        "supplier.written_contract",
        supplier_id=supplier_id,
        covered=covered,
        signed_on=signed_on.isoformat() if signed_on else None,
        ends_on=ends_on.isoformat() if ends_on else None,
    )
    session.commit()
    return view(sup)
