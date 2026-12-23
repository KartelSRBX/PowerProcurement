from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import guard
from app.company import pdf_missing
from app.config import Settings, get_settings
from app.currency import to_eur
from app.db import get_session
from app.intake.schemas import ParsedRequest
from app.mail.sender import MailSender, SendFailed, SendRefused
from app.models import (
    CustomerQuote,
    MarketPrice,
    Offer,
    OrderFile,
    Outcome,
    PriceEvent,
    PurchaseOrder,
    QuoteFile,
    RequestItem,
    Rfq,
    ShortlistEntry,
    Supplier,
)
from app.orders import document as order_doc
from app.pipeline import compare, delivery, invoices, savings, second, signals, summary, urgency
from app.pipeline import service as svc
from app.quotes import pdf as quote_pdf
from app.scoring.scoring import Weights

router = APIRouter(tags=["pipeline"])


def get_sender(settings: Settings = Depends(get_settings)) -> MailSender:
    return MailSender(settings)


def guarded(fn, *args, **kwargs):
    """Map domain errors to HTTP codes in one place."""
    try:
        return fn(*args, **kwargs)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except svc.PipelineError as exc:
        raise HTTPException(409, str(exc)) from exc
    except SendRefused as exc:
        raise HTTPException(403, str(exc)) from exc
    except SendFailed as exc:
        raise HTTPException(502, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def demo_only(settings: Settings = Depends(get_settings)) -> None:
    """For the routes that make up data: they do not exist for a company's own installation."""
    if not settings.demo_data:
        raise HTTPException(403, "demo data is switched off in this installation")


def _dump(row, *skip: str) -> dict:
    return {c.name: getattr(row, c.name) for c in row.__table__.columns if c.name not in skip}


# ---- payloads ---------------------------------------------------------------------------------


class ManualRequestIn(BaseModel):
    sender: str
    subject: str
    body: str = ""
    parsed: ParsedRequest
    confirmed_by: str
    message_id: str | None = None


class SelectIn(BaseModel):
    selected: bool


class RfqEditIn(BaseModel):
    subject: str | None = None
    body: str | None = None


class QuoteEditIn(RfqEditIn):
    vat_rate: float | None = Field(default=None, ge=0, le=100)  # null = no VAT is charged


class DecisionIn(BaseModel):
    approve: bool
    decided_by: str


class LineIn(BaseModel):
    item_id: int
    unit_price: float
    moq: float | None = None


class OfferIn(BaseModel):
    supplier_id: int
    total_price: float
    currency: str
    lead_time_days: int
    covers_all_items: bool = True
    moq_ok: bool = True
    valid_until: date | None = None
    incoterm: str | None = None
    incoterm_place: str | None = None
    payment_days: int | None = None
    lines: list[LineIn] | None = Field(default=None, max_length=1000)


class WeightsIn(BaseModel):
    price: int = 30
    lead_time: int = 20
    reliability: int = 20
    terms: int = 15
    external_risk: int = 15


class QuoteIn(BaseModel):
    offer_id: int
    markup: float | None = None
    currency: str = "EUR"
    created_by: str


class OutcomeIn(BaseModel):
    kind: str
    price: float | None = None
    currency: str | None = None
    reason: str | None = None
    confirmed_by: str


class ApprovalIn(BaseModel):
    approved_by: str


class OrderIn(ApprovalIn):
    accept_expired: bool = False  # the supplier confirmed that the expired offer still holds


class InvoiceIn(BaseModel):
    approved_by: str
    subject: str | None = None
    body: str | None = None


# ---- routes ---------------------------------------------------------------------------------------


@router.post("/requests/manual")
def manual_request(body: ManualRequestIn, session: Session = Depends(get_session)):
    row = guarded(
        svc.create_manual_request,
        session,
        body.sender,
        body.subject,
        body.body,
        body.parsed,
        body.confirmed_by,
        body.message_id,
    )
    return {"id": row.id, "status": row.status}


class UrgencyIn(BaseModel):
    changed_by: str
    urgent: bool = False
    respond_by: date | None = None
    note: str = Field(default="", max_length=300)


@router.get("/summary/today")
def summary_today(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return summary.daily(session, settings)


@router.get("/requests/urgent")
def urgent_board(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return urgency.board(session, settings)


@router.get("/requests/{request_id}/urgency")
def request_urgency(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return urgency.describe(guarded(svc.get_request, session, request_id), settings)


@router.put("/requests/{request_id}/urgency")
def set_request_urgency(
    request_id: int,
    body: UrgencyIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    req = guarded(
        urgency.set_urgency, session, request_id, body.changed_by, body.urgent, body.respond_by, body.note
    )
    return urgency.describe(req, settings)


@router.get("/requests/{request_id}/pipeline")
def pipeline(request_id: int, session: Session = Depends(get_session)):
    return guarded(svc.stage_of, session, request_id)


@router.get("/requests/{request_id}/items")
def items(request_id: int, session: Session = Depends(get_session)):
    return [_dump(i) for i in svc.items_of(session, request_id)]


@router.post("/requests/{request_id}/discover")
def discover(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(svc.run_discovery, session, settings, request_id)


@router.get("/requests/{request_id}/shortlist")
def shortlist(request_id: int, session: Session = Depends(get_session)):
    rows = session.scalars(
        select(ShortlistEntry).where(ShortlistEntry.request_id == request_id).order_by(ShortlistEntry.rank)
    )
    out = []
    for e in rows:
        sup = session.get(Supplier, e.supplier_id)
        out.append({**_dump(e), "supplier": sup.name, "country": sup.country})
    return out


@router.post("/requests/{request_id}/shortlist/{supplier_id}")
def select_supplier(
    request_id: int, supplier_id: int, body: SelectIn, session: Session = Depends(get_session)
):
    guarded(svc.set_supplier_selected, session, request_id, supplier_id, body.selected)
    return {"ok": True}


@router.get("/requests/{request_id}/market-prices")
def market_prices(request_id: int, session: Session = Depends(get_session)):
    rows = session.execute(
        select(MarketPrice, RequestItem)
        .join(RequestItem, MarketPrice.request_item_id == RequestItem.id)
        .where(RequestItem.request_id == request_id)
    ).all()
    return [{**_dump(m), "item": i.description, "label": "unconfirmed (demo catalog)"} for m, i in rows]


@router.post("/requests/{request_id}/rfqs/draft")
def draft(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    guarded(svc.draft_rfqs, session, settings, request_id)
    return list_rfqs(request_id, session)


@router.get("/requests/{request_id}/rfqs")
def list_rfqs(request_id: int, session: Session = Depends(get_session)):
    out = []
    for r in session.scalars(select(Rfq).where(Rfq.request_id == request_id).order_by(Rfq.id)):
        out.append({**_dump(r), "supplier": session.get(Supplier, r.supplier_id).name})
    return out


@router.patch("/rfqs/{rfq_id}")
def edit_rfq(rfq_id: int, body: RfqEditIn, request: Request, session: Session = Depends(get_session)):
    rfq = guarded(svc.edit_rfq, session, rfq_id, body.subject, body.body)
    guard.remember_editor(request, rfq)
    session.commit()
    return _dump(rfq)


@router.post("/rfqs/{rfq_id}/decision")
def decide_rfq(
    rfq_id: int,
    body: DecisionIn,
    request: Request,
    session: Session = Depends(get_session),
    sender: MailSender = Depends(get_sender),
):
    rfq = session.get(Rfq, rfq_id)
    guard.not_author(request, rfq.edited_by if rfq else None, "this RFQ")
    return _dump(guarded(svc.decide_rfq, session, sender, rfq_id, body.approve, body.decided_by))


@router.post("/requests/{request_id}/offers")
def add_offer(
    request_id: int,
    body: OfferIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return _dump(guarded(svc.add_offer, session, settings, request_id, **body.model_dump()))


@router.post("/requests/{request_id}/offers/simulate", dependencies=[Depends(demo_only)])
def simulate(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return [_dump(o) for o in guarded(svc.simulate_offers, session, settings, request_id)]


@router.get("/requests/{request_id}/offers")
def offers(request_id: int, session: Session = Depends(get_session)):
    return [_dump(o) for o in session.scalars(select(Offer).where(Offer.request_id == request_id))]


@router.get("/requests/{request_id}/comparison")
def comparison(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(compare.compare_offers, session, settings, request_id)


@router.get("/requests/{request_id}/comparison.xlsx")
def comparison_xlsx(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    data = guarded(compare.comparison_xlsx, session, settings, request_id)
    return Response(
        data,
        media_type=compare.XLSX,
        headers={"content-disposition": f'attachment; filename="request-{request_id}-comparison.xlsx"'},
    )


@router.post("/requests/{request_id}/score")
def score(
    request_id: int,
    body: WeightsIn | None = None,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    w = Weights(**(body.model_dump() if body else {}))
    return guarded(svc.score_request, session, settings, request_id, w)


@router.post("/requests/{request_id}/quotes")
def create_quote(
    request_id: int,
    body: QuoteIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return _dump(
        guarded(
            svc.create_quote,
            session,
            settings,
            request_id,
            body.offer_id,
            body.markup,
            body.currency,
            body.created_by,
        )
    )


@router.get("/requests/{request_id}/quotes")
def quotes(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    sent_with_pdf = set(session.scalars(select(QuoteFile.quote_id)))
    can_make = not pdf_missing(settings)
    return [
        _dump(q)
        | {
            "price_eur": round(to_eur(q.price, q.currency, settings), 2),
            "has_pdf": q.id in sent_with_pdf if q.status == "sent" else can_make,
            "order_pdf": can_make,  # whether an order placed now would carry its documents
        }
        for q in session.scalars(select(CustomerQuote).where(CustomerQuote.request_id == request_id))
    ]


@router.patch("/quotes/{quote_id}")
def edit_quote(quote_id: int, body: QuoteEditIn, request: Request, session: Session = Depends(get_session)):
    q = session.get(CustomerQuote, quote_id)
    if q is None:
        raise HTTPException(404, "quote not found")
    if q.status != "draft":
        raise HTTPException(409, "only drafts can be edited")
    q.subject, q.body = body.subject or q.subject, body.body or q.body
    if "vat_rate" in body.model_fields_set:
        q.vat_rate = body.vat_rate
    guard.remember_editor(request, q)
    session.commit()
    return _dump(q)


@router.get("/quotes/{quote_id}/pdf")
def quote_as_pdf(
    quote_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """The PDF of a quote: the copy that was sent, or for a quote not sent yet how it would look today."""
    q = session.get(CustomerQuote, quote_id)
    if q is None:
        raise HTTPException(404, "quote not found")
    kept = quote_pdf.sent_file(session, quote_id)
    if kept is None and q.status == "sent":
        raise HTTPException(404, "this quote was sent without a PDF")
    content = kept.content if kept else guarded(quote_pdf.build, session, settings, q)
    name = kept.filename if kept else quote_pdf.filename(q)
    return Response(
        content, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'}
    )


@router.post("/quotes/{quote_id}/decision")
def decide_quote(
    quote_id: int,
    body: DecisionIn,
    request: Request,
    session: Session = Depends(get_session),
    sender: MailSender = Depends(get_sender),
):
    quote = session.get(CustomerQuote, quote_id)
    guard.not_author(request, quote.edited_by if quote else None, "this quote")
    return _dump(guarded(svc.decide_quote, session, sender, quote_id, body.approve, body.decided_by))


@router.post("/quotes/{quote_id}/outcome")
def outcome(quote_id: int, body: OutcomeIn, session: Session = Depends(get_session)):
    return _dump(
        guarded(
            svc.record_outcome,
            session,
            quote_id,
            body.kind,
            body.price,
            body.currency,
            body.reason,
            body.confirmed_by,
        )
    )


@router.post("/requests/{request_id}/orders")
def order(
    request_id: int,
    body: OrderIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    sender: MailSender = Depends(get_sender),
):
    def attempt():
        try:
            return svc.create_po(
                session, sender, settings, request_id, body.approved_by, accept_expired=body.accept_expired
            )
        except svc.SecondPersonNeeded as exc:
            return exc

    out = guarded(attempt)
    if isinstance(out, svc.SecondPersonNeeded):
        # The risk rules want a second person: that is not a failure, the order waits for them.
        content = {"needs_second_person": True, "detail": str(out)}
        content.update(svc.order_risks(session, settings, request_id))
        return JSONResponse(status_code=202, content=content)
    return _dump(out)


class SecondDecisionIn(BaseModel):
    decided_by: str
    approve: bool
    comment: str = ""


@router.get("/requests/{request_id}/order-risks")
def order_risks(
    request_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    """What would make this order need a second person, and the ask that is waiting, if any."""
    return guarded(svc.order_risks, session, settings, request_id)


@router.post("/requests/{request_id}/second-approval")
def decide_second_approval(
    request_id: int,
    body: SecondDecisionIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    sender: MailSender = Depends(get_sender),
):
    """A different person confirms (the order is created) or rejects an order that needs two."""
    out = guarded(
        svc.decide_second, session, sender, settings, request_id, body.decided_by, body.approve, body.comment
    )
    return out if isinstance(out, dict) else _dump(out)


@router.get("/second-approvals")
def second_approvals(status: str = "pending", session: Session = Depends(get_session)):
    return guarded(second.listing, session, status)


@router.post("/orders/{po_id}/invoice-request")
def invoice(
    po_id: int,
    body: InvoiceIn,
    session: Session = Depends(get_session),
    sender: MailSender = Depends(get_sender),
    settings: Settings = Depends(get_settings),
):
    return _dump(
        guarded(
            svc.request_invoice, session, sender, po_id, body.approved_by, settings, body.subject, body.body
        )
    )


@router.get("/orders/{po_id}/invoice-draft")
def invoice_draft(
    po_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(svc.invoice_draft, session, settings, po_id)


class DeliveryIn(BaseModel):
    changed_by: str
    promised_date: date | None = None
    status: str | None = None
    delivered_date: date | None = None
    reason: str = Field(default="", max_length=300)


@router.get("/orders/{po_id}/delivery")
def delivery_record(po_id: int, session: Session = Depends(get_session)):
    return guarded(delivery.view, session, po_id)


@router.put("/orders/{po_id}/delivery")
def update_delivery(po_id: int, body: DeliveryIn, session: Session = Depends(get_session)):
    return guarded(delivery.update, session, po_id, **body.model_dump())


class InvoiceLineIn(BaseModel):
    item_id: int
    quantity: float
    unit_price: float


class SupplierInvoiceIn(BaseModel):
    entered_by: str
    number: str = Field(max_length=64)
    invoice_date: date
    currency: str
    total_net: float
    vat_amount: float | None = None
    lines: list[InvoiceLineIn] | None = None
    note: str = Field(default="", max_length=300)


class InvoiceActionIn(BaseModel):
    by: str
    reason: str = Field(default="", max_length=300)


@router.get("/supplier-invoices/mismatches")
def invoice_mismatches(
    kind: str | None = None,
    show: str = "open",
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return guarded(invoices.mismatches, session, settings, kind, show)


@router.get("/orders/{po_id}/supplier-invoice")
def supplier_invoice(
    po_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(invoices.view, session, settings, po_id)


@router.put("/orders/{po_id}/supplier-invoice")
def save_supplier_invoice(
    po_id: int,
    body: SupplierInvoiceIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    data = body.model_dump()
    return guarded(invoices.save, session, settings, po_id, **data)


@router.delete("/orders/{po_id}/supplier-invoice")
def delete_supplier_invoice(
    po_id: int,
    removed_by: str,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return guarded(invoices.remove, session, settings, po_id, removed_by)


@router.post("/orders/{po_id}/supplier-invoice/accept")
def accept_supplier_invoice(
    po_id: int,
    body: InvoiceActionIn,
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    entered = invoices._get(session, po_id)
    guard.not_author(request, entered.entered_by if entered else None, "this invoice")
    return guarded(invoices.accept, session, settings, po_id, body.by, body.reason)


class BaselineIn(BaseModel):
    set_by: str
    basis: str
    amount_eur: float | None = None
    note: str = Field(default="", max_length=300)


@router.get("/orders/{po_id}/savings")
def order_savings(
    po_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(savings.view, session, settings, po_id)


@router.put("/orders/{po_id}/savings/baseline")
def set_baseline(
    po_id: int,
    body: BaselineIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return guarded(savings.set_baseline, session, settings, po_id, **body.model_dump())


@router.delete("/orders/{po_id}/savings/baseline")
def clear_baseline(
    po_id: int,
    cleared_by: str,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    return guarded(savings.clear_baseline, session, settings, po_id, cleared_by)


@router.get("/savings")
def savings_ledger(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return savings.ledger(session, settings)


@router.get("/savings/export.xlsx")
def savings_export(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return Response(
        savings.ledger_xlsx(session, settings),
        media_type=compare.XLSX,
        headers={"content-disposition": 'attachment; filename="savings-ledger.xlsx"'},
    )


@router.get("/requests/{request_id}/signals")
def article_signals(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    return guarded(signals.for_request, session, settings, request_id)


@router.get("/requests/{request_id}/price-events")
def price_events(request_id: int, session: Session = Depends(get_session)):
    rows = session.scalars(
        select(PriceEvent).where(PriceEvent.request_id == request_id).order_by(PriceEvent.id)
    )
    return [_dump(p) for p in rows]


@router.get("/requests/{request_id}/orders")
def list_orders(request_id: int, session: Session = Depends(get_session)):
    kinds: dict[int, list[str]] = {}
    for order_id, kind in session.execute(select(OrderFile.order_id, OrderFile.kind).order_by(OrderFile.id)):
        kinds.setdefault(order_id, []).append(kind)
    return [
        _dump(p) | {"number": order_doc.number_of(p), "files": kinds.get(p.id, [])}
        for p in session.scalars(select(PurchaseOrder).where(PurchaseOrder.request_id == request_id))
    ]


@router.get("/requests/{request_id}/order-preview")
def order_preview(
    request_id: int, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """The order PDF as the supplier would receive it now; nothing is created or sent."""
    content = guarded(svc.preview_order, session, settings, request_id)
    headers = {"Content-Disposition": f'inline; filename="PO-{request_id:05d}-draft.pdf"'}
    return Response(content, media_type=order_doc.MIME["pdf"], headers=headers)


@router.get("/orders/{po_id}/document/{kind}")
def order_document(po_id: int, kind: order_doc.Kind, session: Session = Depends(get_session)):
    """The document that was sent with the order."""
    kept = order_doc.sent_file(session, po_id, kind)
    if kept is None:
        raise HTTPException(404, "this order was sent without a document")
    where = "inline" if kind == "pdf" else "attachment"
    headers = {"Content-Disposition": f'{where}; filename="{kept.filename}"'}
    return Response(kept.content, media_type=order_doc.MIME[kind], headers=headers)


@router.get("/requests/{request_id}/outcomes")
def list_outcomes(request_id: int, session: Session = Depends(get_session)):
    rows = session.scalars(
        select(Outcome)
        .join(CustomerQuote, Outcome.quote_id == CustomerQuote.id)
        .where(CustomerQuote.request_id == request_id)
    )
    return [_dump(o) for o in rows]


@router.get("/suppliers")
def suppliers(session: Session = Depends(get_session)):
    return [_dump(s) for s in session.scalars(select(Supplier).order_by(Supplier.name))]
