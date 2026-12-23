from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.assist import review
from app.config import Settings, get_settings
from app.crm import service as svc
from app.db import get_session
from app.pipeline.api import demo_only, guarded
from app.suppliers import articles as articles_notes
from app.suppliers import bank, compliance, duplicates, profile, written_contracts

router = APIRouter(tags=["crm"])


@router.get("/config")
def config(settings: Settings = Depends(get_settings)):
    return svc.public_config(settings)


# ---- mail -------------------------------------------------------------------------------------


@router.get("/mail")
def mail(folder: str = "all", q: str = "", session: Session = Depends(get_session)):
    return svc.mail_feed(session, folder, q)


class AttachIn(BaseModel):
    request_id: int
    supplier_id: int
    by: str


class ByIn(BaseModel):
    by: str


@router.get("/mail/unattached")
def unattached(session: Session = Depends(get_session)):
    return svc.unattached_mail(session)


@router.post("/mail/{email_id}/attach")
def attach(email_id: int, body: AttachIn, session: Session = Depends(get_session)):
    row = guarded(svc.attach_mail, session, email_id, body.request_id, body.supplier_id, body.by)
    return {"id": row.id, "route": row.route, "request_id": row.route_request_id}


@router.post("/mail/{email_id}/not-supplier")
def not_supplier(email_id: int, body: ByIn, session: Session = Depends(get_session)):
    row = guarded(svc.mark_not_supplier, session, email_id, body.by)
    return {"id": row.id, "route": row.route}


@router.post("/mail/demo-load", dependencies=[Depends(demo_only)])
def demo_load(session: Session = Depends(get_session)):
    return {"added": svc.load_demo_inbox(session)}


@router.get("/approvals")
def approvals(
    status: str = "pending",
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return svc.approvals(session, settings, "pending" if status == "pending" else "decided")


@router.get("/approvals/stats")
def approval_stats(days: int = 30, session: Session = Depends(get_session)):
    """How long letters take to be decided and how often their text differs from the template."""
    return review.stats(session, max(1, min(days, 365)))


# ---- analytics --------------------------------------------------------------------------------


@router.get("/analytics/messages")
def analytics(days: int = 30, session: Session = Depends(get_session)):
    return svc.message_analytics(session, max(1, min(days, 180)))


# ---- suppliers --------------------------------------------------------------------------------


class SupplierIn(BaseModel):
    name: str
    country: str
    email: str
    categories: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    age_years: int = 0
    vat_verified: bool = False
    deals_count: int = 0
    framework_contract: bool = False
    payment_terms_days: int = 0
    warranty_months: int = 0
    sanctioned: bool = False
    brands: list[str] = Field(default_factory=list)
    product_types: list[str] = Field(default_factory=list)
    brand_tiers: dict[str, str] = Field(default_factory=dict)
    tax_id: str | None = None
    changed_by: str


class SupplierPatch(BaseModel):
    changes: dict[str, Any]
    changed_by: str


class CatalogLineIn(BaseModel):
    keyword: str
    description: str
    unit_price: float
    currency: str
    moq: int = 1
    lead_time_days: int
    valid_until: date
    changed_by: str


class CatalogImportIn(BaseModel):
    csv: str
    changed_by: str
    dry_run: bool = True


class DuplicateReviewIn(BaseModel):
    supplier_a_id: int
    supplier_b_id: int
    verdict: str
    note: str = Field(max_length=300)
    reviewed_by: str


@router.get("/suppliers/duplicates")
def supplier_duplicates(include_reviewed: bool = False, session: Session = Depends(get_session)):
    return duplicates.listing(session, include_reviewed)


@router.post("/suppliers/duplicates/review")
def review_duplicate(body: DuplicateReviewIn, session: Session = Depends(get_session)):
    return guarded(
        duplicates.review,
        session,
        body.supplier_a_id,
        body.supplier_b_id,
        body.verdict,
        body.note,
        body.reviewed_by,
    )


@router.delete("/suppliers/duplicates/review/{review_id}")
def clear_duplicate_review(review_id: int, removed_by: str, session: Session = Depends(get_session)):
    guarded(duplicates.clear_review, session, review_id, removed_by)
    return duplicates.listing(session)


class ScreeningIn(BaseModel):
    checked_by: str
    checked_on: date
    list_name: str = Field(max_length=160)
    result: str
    note: str = Field(default="", max_length=300)


class ScheduleIn(BaseModel):
    changed_by: str
    period_months: int | None = Field(default=None, ge=1, le=60)
    next_check_on: date | None = None


class BeneficiaryIn(BaseModel):
    confirmed_by: str
    owners: list[str] = Field(default_factory=list, max_length=20)
    source: str
    confirmed_on: date
    note: str = Field(default="", max_length=300)


@router.get("/suppliers/rechecks")
def supplier_rechecks(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return compliance.rechecks(session, settings)


class WrittenContractIn(BaseModel):
    covered: bool | None = None
    signed_on: date | None = None
    ends_on: date | None = None
    changed_by: str


@router.get("/suppliers/written-contracts")
def supplier_written_contracts(session: Session = Depends(get_session)):
    return written_contracts.listing(session)


@router.put("/suppliers/{supplier_id}/written-contract")
def set_written_contract(supplier_id: int, body: WrittenContractIn, session: Session = Depends(get_session)):
    return guarded(written_contracts.record, session, supplier_id, **body.model_dump())


@router.get("/suppliers/{supplier_id}/compliance")
def supplier_compliance(
    supplier_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(compliance.view, session, settings, supplier_id)


@router.post("/suppliers/{supplier_id}/screenings")
def add_screening(
    supplier_id: int,
    body: ScreeningIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    guarded(compliance.record_screening, session, supplier_id, **body.model_dump())
    return compliance.view(session, settings, supplier_id)


@router.delete("/screenings/{screening_id}")
def remove_screening(
    screening_id: int,
    removed_by: str,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    supplier_id = guarded(compliance.remove_screening, session, screening_id, removed_by)
    return compliance.view(session, settings, supplier_id)


@router.put("/suppliers/{supplier_id}/recheck-schedule")
def set_recheck_schedule(
    supplier_id: int,
    body: ScheduleIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    guarded(
        compliance.set_schedule, session, supplier_id, body.changed_by, body.period_months, body.next_check_on
    )
    return compliance.view(session, settings, supplier_id)


@router.put("/suppliers/{supplier_id}/beneficiary")
def set_beneficiary(
    supplier_id: int,
    body: BeneficiaryIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    guarded(compliance.set_beneficiary, session, supplier_id, **body.model_dump())
    return compliance.view(session, settings, supplier_id)


@router.get("/suppliers/overview")
def suppliers_overview(
    q: str = "",
    country: str = "",
    category: str = "",
    brand: str = "",
    tier: str = "",
    check: str = "",
    status: str = "",
    sort: str = "name",
    dir: str = "asc",
    session: Session = Depends(get_session),
):
    return guarded(
        svc.list_suppliers,
        session,
        q=q,
        country=country,
        category=category,
        brand=brand,
        tier=tier,
        check=check,
        status=status,
        sort=sort,
        direction=dir,
    )


@router.get("/suppliers/facets")
def suppliers_facets(country: str = "", category: str = "", session: Session = Depends(get_session)):
    return profile.facets(session, country, category)


@router.get("/suppliers/checks")
def supplier_checks(result: str = "", session: Session = Depends(get_session)):
    return profile.checks_overview(session, result)


class CheckIn(BaseModel):
    result: str
    checked_by: str
    contact_details: str | None = None
    note: str | None = None


class DiscountIn(BaseModel):
    brand: str
    description: str
    changed_by: str


class WhoIn(BaseModel):
    changed_by: str


@router.post("/suppliers/{supplier_id}/checks")
def add_check(supplier_id: int, body: CheckIn, session: Session = Depends(get_session)):
    row = guarded(
        profile.add_check,
        session,
        supplier_id,
        body.result,
        body.checked_by,
        body.contact_details,
        body.note,
    )
    return profile.check_dict(row)


@router.post("/suppliers/{supplier_id}/discounts")
def add_discount(supplier_id: int, body: DiscountIn, session: Session = Depends(get_session)):
    row = guarded(profile.add_discount, session, supplier_id, body.brand, body.description, body.changed_by)
    return {"id": row.id, "brand": row.brand, "description": row.description}


@router.delete("/suppliers/discounts/{discount_id}")
def remove_discount(discount_id: int, changed_by: str, session: Session = Depends(get_session)):
    guarded(profile.remove_discount, session, discount_id, changed_by)
    return {"ok": True}


@router.get("/suppliers/{supplier_id}")
def supplier(
    supplier_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(svc.supplier_detail, session, supplier_id, settings)


@router.post("/suppliers")
def create_supplier(body: SupplierIn, session: Session = Depends(get_session)):
    data = body.model_dump(exclude={"changed_by"})
    row = guarded(svc.create_supplier, session, data, body.changed_by)
    return {"id": row.id, "possible_duplicates": duplicates.for_supplier(session, row.id)}


@router.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, body: SupplierPatch, session: Session = Depends(get_session)):
    row = guarded(svc.update_supplier, session, supplier_id, body.changes, body.changed_by)
    return {"id": row.id}


@router.post("/suppliers/{supplier_id}/catalog")
def add_catalog_line(supplier_id: int, body: CatalogLineIn, session: Session = Depends(get_session)):
    row = guarded(
        svc.add_catalog_line, session, supplier_id, body.model_dump(exclude={"changed_by"}), body.changed_by
    )
    return {"id": row.id}


@router.post("/suppliers/{supplier_id}/catalog/import")
def import_catalog(supplier_id: int, body: CatalogImportIn, session: Session = Depends(get_session)):
    return guarded(svc.import_price_list, session, supplier_id, body.csv, body.changed_by, body.dry_run)


# ---- articles and quote preview ---------------------------------------------------------------


@router.get("/articles/search")
def articles(
    q: str = "", session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return svc.search_articles(session, settings, q)


class ArticleRecordIn(BaseModel):
    set_by: str
    part_number: str | None = None
    description: str | None = None
    brand: str | None = None
    eol: bool = False
    eol_since: date | None = None
    eol_note: str = Field(default="", max_length=300)


class ArticleAlternateIn(BaseModel):
    set_by: str
    part_number: str | None = None
    description: str | None = None
    alt_part_number: str | None = None
    alt_description: str | None = None
    kind: str
    note: str = Field(default="", max_length=300)


@router.get("/articles/notes")
def article_notes(q: str = "", session: Session = Depends(get_session)):
    return articles_notes.listing(session, q)


@router.put("/articles/notes")
def set_article_note(body: ArticleRecordIn, session: Session = Depends(get_session)):
    return guarded(articles_notes.set_record, session, **body.model_dump())


@router.delete("/articles/notes/{record_id}")
def remove_article_note(record_id: int, removed_by: str, session: Session = Depends(get_session)):
    guarded(articles_notes.remove_record, session, record_id, removed_by)
    return articles_notes.listing(session)


@router.post("/articles/alternates")
def add_article_alternate(body: ArticleAlternateIn, session: Session = Depends(get_session)):
    return guarded(articles_notes.add_alternate, session, **body.model_dump())


@router.delete("/articles/alternates/{alt_id}")
def remove_article_alternate(alt_id: int, removed_by: str, session: Session = Depends(get_session)):
    guarded(articles_notes.remove_alternate, session, alt_id, removed_by)
    return articles_notes.listing(session)


# ---- supplier bank details: a proposal, a call, a second person ----------------------------------


class BankProposalIn(BaseModel):
    proposed_by: str
    account: str = Field(max_length=60)
    holder: str = Field(max_length=200)
    bank_name: str | None = Field(default=None, max_length=200)
    swift: str | None = Field(default=None, max_length=11)
    reason: str = Field(max_length=300)
    callback_by: str
    callback_person: str = Field(max_length=200)
    callback_source: str
    callback_on: date
    callback_note: str = Field(default="", max_length=300)


class BankDecisionIn(BaseModel):
    decided_by: str
    approve: bool
    comment: str = Field(default="", max_length=300)


@router.get("/suppliers/{supplier_id}/bank")
def supplier_bank(
    supplier_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(bank.view, session, settings, supplier_id)


@router.post("/suppliers/{supplier_id}/bank/proposals")
def propose_bank(
    supplier_id: int,
    body: BankProposalIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    guarded(bank.propose, session, settings, supplier_id, **body.model_dump())
    return bank.view(session, settings, supplier_id)


@router.get("/bank-proposals")
def bank_proposals(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return bank.pending_list(session, settings)


@router.post("/bank-proposals/{change_id}/decision")
def decide_bank(
    change_id: int,
    body: BankDecisionIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    row = guarded(bank.decide, session, settings, change_id, body.decided_by, body.approve, body.comment)
    return bank.view(session, settings, row["supplier_id"])


@router.post("/bank-proposals/{change_id}/withdraw")
def withdraw_bank(
    change_id: int,
    by: str,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    row = guarded(bank.withdraw, session, settings, change_id, by)
    return bank.view(session, settings, row["supplier_id"])


@router.get("/requests/{request_id}/articles")
def request_articles(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(svc.match_request_items, session, settings, request_id)


@router.get("/requests/{request_id}/quote-preview")
def quote_preview(
    request_id: int,
    offer_id: int,
    markup: float,
    currency: str = "EUR",
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return guarded(svc.quote_preview, session, settings, request_id, offer_id, markup, currency)
