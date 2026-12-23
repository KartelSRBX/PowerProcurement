"""The deal pipeline, steps 2-8. Every outward action takes a named person and goes through MailSender.
Numbers come from code. Letters come from templates, or from the model when AI is on and its text passes
the checks in app.assist.drafts; the AI-assisted steps live in app.assist."""

import hashlib
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.assist.drafts import invoice_text, quote_text, rfq_text
from app.assist.pool import augment_shortlist
from app.company import pdf_missing, signature
from app.config import Settings
from app.currency import CURRENCIES, convert, to_eur
from app.intake.routing import rfq_message_id
from app.intake.schemas import ParsedRequest
from app.intake.service import sync_items
from app.legal.incoterms import CODES as INCOTERM_CODES
from app.legal.service import blocker as legal_blocker
from app.mail.sender import Attachment, MailSender, OutboundMail
from app.models import (
    AuditLog,
    CustomerQuote,
    CustomerRequest,
    DeliveryEvent,
    Letter,
    MarketPrice,
    Offer,
    OfferLine,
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
from app.orders.templates import po_letter
from app.pipeline import second
from app.pricing.incoterm_notes import carriage_flag
from app.pricing.offer_cost import cost_for
from app.pricing.service import fetch_target_prices, target_total_eur
from app.quotes import pdf as quote_pdf
from app.rfq.templates import ItemLine, pick_language
from app.scoring.scoring import OfferFacts, SupplierFacts, Weights, score_delivery_history, score_offers
from app.suppliers.performance import performance
from app.suppliers.shortlist import build_shortlist, catalog_lines_for

STANDARD_VAT = 20.0  # percent, the general rate in Serbia; a person can change it on a draft quote


class PipelineError(Exception):
    """A step cannot run yet; the message says what is missing."""


def _audit(session: Session, actor: str, actor_id: str | None, action: str, **payload) -> None:
    session.add(AuditLog(actor=actor, actor_id=actor_id, action=action, payload=payload))


def _need_person(name: str) -> str:
    if not name.strip():
        raise PipelineError("a named person is required for this action")
    return name.strip()


def get_request(session: Session, request_id: int) -> CustomerRequest:
    row = session.get(CustomerRequest, request_id)
    if row is None:
        raise LookupError(f"request {request_id} not found")
    return row


def items_of(session: Session, request_id: int) -> list[RequestItem]:
    return list(
        session.scalars(
            select(RequestItem).where(RequestItem.request_id == request_id).order_by(RequestItem.id)
        )
    )


def _lines(items: list[RequestItem]) -> list[ItemLine]:
    return [ItemLine(i.description, i.quantity, i.part_number) for i in items]


def _ref(request_id: int) -> str:
    return f"PP-{request_id:05d}"


def _customer_language(req: CustomerRequest) -> str:
    return req.parsed.get("language") if req.parsed.get("language") in ("sr", "en") else "en"


# ---- Step 1b: a request entered without AI ---------------------------------------------------


def create_manual_request(
    session: Session,
    sender: str,
    subject: str,
    body: str,
    parsed: ParsedRequest,
    confirmed_by: str,
    message_id: str | None = None,
) -> CustomerRequest:
    by = _need_person(confirmed_by)
    stamp = datetime.now().astimezone()
    if message_id and session.scalar(select(CustomerRequest).where(CustomerRequest.message_id == message_id)):
        raise PipelineError("a request for this email already exists")
    row = CustomerRequest(
        message_id=message_id or f"manual-{stamp.timestamp():.6f}",
        sender=sender,
        subject=subject,
        body=body,
        received_at=stamp,
        status="confirmed",
        parsed=parsed.model_dump(mode="json"),
        confidence=1.0,
        model="manual",
        prompt_version="manual",
        confirmed_by=by,
    )
    session.add(row)
    session.flush()
    sync_items(session, row)
    _audit(session, "human", by, "request.created_manually", request_id=row.id)
    session.commit()
    return row


# ---- Steps 2-3 --------------------------------------------------------------------------------


def run_discovery(session: Session, settings: Settings, request_id: int) -> dict:
    req = get_request(session, request_id)
    if req.status != "confirmed":
        raise PipelineError("the request must be confirmed by a person first")
    items = items_of(session, request_id)
    if not items or any(i.quantity is None for i in items):
        raise PipelineError("every item needs a quantity before suppliers and prices can be looked up")
    shortlist = build_shortlist(session, req)
    ai = augment_shortlist(session, settings, req, items)
    targets = fetch_target_prices(session, settings, request_id)
    return {
        "ai": ai,
        "shortlist": len(shortlist),
        "items_with_target": sum(v is not None for v in targets.values()),
        "target_total_eur": target_total_eur(session, request_id, targets),
    }


def set_supplier_selected(session: Session, request_id: int, supplier_id: int, selected: bool) -> None:
    entry = session.scalar(
        select(ShortlistEntry).where(
            ShortlistEntry.request_id == request_id, ShortlistEntry.supplier_id == supplier_id
        )
    )
    if entry is None:
        raise LookupError("supplier is not on this shortlist")
    entry.selected = selected
    session.commit()


# ---- Step 4: RFQ drafts and the approval queue ------------------------------------------------


def draft_rfqs(session: Session, settings: Settings, request_id: int) -> list[Rfq]:
    req = get_request(session, request_id)
    items = items_of(session, request_id)
    existing = {r.supplier_id for r in session.scalars(select(Rfq).where(Rfq.request_id == request_id))}
    chosen = session.scalars(
        select(ShortlistEntry).where(
            ShortlistEntry.request_id == request_id, ShortlistEntry.selected.is_(True)
        )
    )
    created = []
    for entry in chosen:
        if entry.supplier_id in existing:
            continue
        sup = session.get(Supplier, entry.supplier_id)
        lang = pick_language(sup.languages)
        subject, body, drafted_by = draft = rfq_text(
            session, settings, lang, sup.name, _lines(items), req.parsed.get("needed_by"), _ref(request_id)
        )
        rfq = Rfq(
            request_id=request_id,
            supplier_id=sup.id,
            language=lang,
            subject=subject,
            body=body,
            drafted_by=drafted_by,
            template_body=draft.template,
        )
        session.add(rfq)
        created.append(rfq)
    if not created and not existing:
        raise PipelineError("no suppliers are selected; run discovery and select at least one")
    session.commit()
    return created


def edit_rfq(session: Session, rfq_id: int, subject: str | None, body: str | None) -> Rfq:
    rfq = session.get(Rfq, rfq_id)
    if rfq is None:
        raise LookupError("rfq not found")
    if rfq.status != "draft":
        raise PipelineError("only drafts can be edited")
    rfq.subject, rfq.body = subject or rfq.subject, body or rfq.body
    session.commit()
    return rfq


def claim_draft(session: Session, model, row_id: int) -> None:
    """Take a draft out of 'draft' before sending, so two clicks or requests cannot both send it."""
    taken = session.execute(
        update(model).where(model.id == row_id, model.status == "draft").values(status="sending")
    )
    session.commit()
    if taken.rowcount != 1:
        raise PipelineError("this letter is already being handled")


def release_draft(session: Session, row) -> None:
    """The send failed: put the draft back so the person can try again."""
    session.rollback()
    session.execute(update(type(row)).where(type(row).id == row.id).values(status="draft"))
    session.commit()


INTERRUPTED = "send.interrupted"
LETTER_MODELS = {"rfq": Rfq, "letter": Letter, "quote": CustomerQuote}  # as in the approval queue's keys


def recover_interrupted(session: Session) -> int:
    """Run at start. A letter still in 'sending' was being sent when the program stopped, and nobody can
    know from here whether it left. It goes back to the approval queue, which says so: a person looks in
    the sent mail and decides."""
    found = 0
    for kind, model in LETTER_MODELS.items():
        for row in session.scalars(select(model).where(model.status == "sending")):
            row.status = "draft"
            _audit(session, "system", None, INTERRUPTED, letter=f"{kind}:{row.id}")
            found += 1
    session.commit()
    return found


def interrupted_letters(session: Session) -> set[str]:
    rows = session.scalars(select(AuditLog).where(AuditLog.action == INTERRUPTED))
    return {r.payload["letter"] for r in rows}


def send_claimed(session: Session, sender: MailSender, row, mail: OutboundMail) -> str:
    try:
        return sender.send(mail)
    except Exception:
        release_draft(session, row)
        raise


def decide_rfq(session: Session, sender: MailSender, rfq_id: int, approve: bool, decided_by: str) -> Rfq:
    by = _need_person(decided_by)
    rfq = session.get(Rfq, rfq_id)
    if rfq is None:
        raise LookupError("rfq not found")
    if rfq.status != "draft":
        raise PipelineError(f"this letter is already {rfq.status}")
    claim_draft(session, Rfq, rfq_id)
    session.refresh(rfq)
    if approve:
        sup = session.get(Supplier, rfq.supplier_id)
        rfq.sent_to = send_claimed(
            session,
            sender,
            rfq,
            OutboundMail(sup.email, rfq.subject, rfq.body, approved_by=by, message_id=rfq_message_id(rfq.id)),
        )
        rfq.status = "sent"
        rfq.sent_at = datetime.now(UTC)
    else:
        rfq.status = "rejected"
    rfq.decided_by, rfq.decided_at = by, datetime.now(UTC)
    _audit(session, "human", by, "rfq.approved" if approve else "rfq.rejected", rfq_id=rfq_id)
    session.commit()
    return rfq


# ---- Step 5: offers and scoring -----------------------------------------------------------------


def clean_terms(
    valid_until: date | None = None,
    incoterm: str | None = None,
    incoterm_place: str | None = None,
    payment_days: int | None = None,
) -> dict:
    """Check the optional offer terms and return them in the form stored. A supplier may leave any of
    them out; what is given must be sensible, so a typo does not silently skew a comparison."""
    code = (incoterm or "").strip().upper() or None
    if code and code not in INCOTERM_CODES:
        raise PipelineError(f"unknown Incoterms rule {code}: use one of {', '.join(INCOTERM_CODES)}")
    place = (incoterm_place or "").strip() or None
    if place and not code:
        raise PipelineError("an Incoterms place needs the Incoterms rule too")
    if payment_days is not None and not 0 <= payment_days <= 365:
        raise PipelineError("payment term must be from 0 to 365 days")
    return {
        "valid_until": valid_until,
        "incoterm": code,
        "incoterm_place": place[:120] if place else None,
        "payment_days": payment_days,
    }


MAX_TOTAL = 1_000_000_000
MAX_LEAD_DAYS = 3650


def check_offer_numbers(total_price: float, lead_time_days: int) -> None:
    if not 0 < total_price <= MAX_TOTAL:  # also refuses NaN
        raise PipelineError("the total price must be above zero and below a billion")
    if not 0 <= lead_time_days <= MAX_LEAD_DAYS:
        raise PipelineError(f"the lead time must be from 0 to {MAX_LEAD_DAYS} days")


def lines_flag(session: Session, offer: Offer) -> str | None:
    """The prices per item against the offer's total, when every item has a price and a quantity."""
    prices = {
        ln.item_id: ln.unit_price
        for ln in session.scalars(select(OfferLine).where(OfferLine.offer_id == offer.id))
    }
    items = items_of(session, offer.request_id)
    if not items or any(i.id not in prices or not i.quantity for i in items):
        return None
    total = sum(prices[i.id] * i.quantity for i in items)
    if abs(total - offer.total_price) <= max(0.05, 0.005 * total):
        return None
    return (
        f"the item prices add up to {total:,.2f} {offer.currency}, the total says "
        f"{offer.total_price:,.2f}: freight, a discount or a typing error"
    )


def term_flags(session: Session, offer: Offer, today: date) -> list[str]:
    """What a buyer should notice about an offer's terms before comparing it. Plain words, no scoring."""
    flags = []
    if (sums := lines_flag(session, offer)) is not None:
        flags.append(sums)
    if offer.valid_until is None:
        flags.append("no validity date: ask how long the price holds")
    elif offer.valid_until < today:
        flags.append(f"offer expired on {offer.valid_until.isoformat()}")
    elif (offer.valid_until - today).days <= 3:
        flags.append(f"offer expires on {offer.valid_until.isoformat()}")
    if offer.incoterm is None:
        flags.append("no Incoterms rule: freight and risk are unclear")
    elif not offer.incoterm_place:
        flags.append(f"{offer.incoterm} needs a named place")
    if (carriage := carriage_flag(offer.incoterm)) is not None:
        flags.append(carriage)
    return flags


def set_lines(session: Session, offer: Offer, lines: list[dict]) -> None:
    """Store the unit price per item and let code decide what follows from it: the offer covers all
    items only if every requested item has a price, and the minimum orders fit only if the quantity
    asked for reaches each stated minimum. A person's tick boxes cannot contradict the lines."""
    items = {i.id: i for i in items_of(session, offer.request_id)}
    seen: set[int] = set()
    for ln in lines:
        item_id = ln["item_id"]
        if item_id not in items:
            raise PipelineError(f"item {item_id} is not part of this request")
        if item_id in seen:
            raise PipelineError(f"item {item_id} is priced twice")
        seen.add(item_id)
        if not ln["unit_price"] > 0:
            raise PipelineError(f"the price of '{items[item_id].description}' must be above zero")
        if ln.get("moq") is not None and ln["moq"] < 0:
            raise PipelineError("a minimum order cannot be negative")
    session.execute(delete(OfferLine).where(OfferLine.offer_id == offer.id))
    for ln in lines:
        session.add(
            OfferLine(
                offer_id=offer.id, item_id=ln["item_id"], unit_price=ln["unit_price"], moq=ln.get("moq")
            )
        )
    offer.covers_all_items = seen == set(items)
    offer.moq_ok = all(
        ln.get("moq") is None or (items[ln["item_id"]].quantity or 0) >= ln["moq"] for ln in lines
    )


def add_offer(
    session: Session,
    settings: Settings,
    request_id: int,
    supplier_id: int,
    total_price: float,
    currency: str,
    lead_time_days: int,
    covers_all_items: bool,
    moq_ok: bool,
    source: str = "manual",
    valid_until: date | None = None,
    incoterm: str | None = None,
    incoterm_place: str | None = None,
    payment_days: int | None = None,
    lines: list[dict] | None = None,
) -> Offer:
    convert(1, currency, "EUR", settings)  # validates the currency
    check_offer_numbers(total_price, lead_time_days)
    terms = clean_terms(valid_until, incoterm, incoterm_place, payment_days)
    offer = Offer(
        request_id=request_id,
        supplier_id=supplier_id,
        total_price=total_price,
        currency=currency,
        lead_time_days=lead_time_days,
        covers_all_items=covers_all_items,
        moq_ok=moq_ok,
        source=source,
        **terms,
    )
    session.add(offer)
    if lines:
        session.flush()
        try:
            set_lines(session, offer, lines)
        except PipelineError:
            session.rollback()  # no offer without valid lines
            raise
    session.commit()
    return offer


def simulate_offers(session: Session, settings: Settings, request_id: int) -> list[Offer]:
    """DEMO ONLY: stands in for suppliers answering, using their synthetic price lists plus a small
    deterministic wobble. Real answers are entered by a person (and later extracted by AI)."""
    items = items_of(session, request_id)
    sent = list(session.scalars(select(Rfq).where(Rfq.request_id == request_id, Rfq.status == "sent")))
    if not sent:
        raise PipelineError("no letter has been sent yet, so there is nobody to answer")
    have = {o.supplier_id for o in session.scalars(select(Offer).where(Offer.request_id == request_id))}
    out = []
    for rfq in sent:
        if rfq.supplier_id in have:
            continue
        lines = [
            [c for c in catalog_lines_for(session, i) if c.supplier_id == rfq.supplier_id] for i in items
        ]
        covered = all(lines)
        total, lead, moq_ok, currency = 0.0, 0, True, "EUR"
        wobble = (
            0.97
            + (int(hashlib.sha256(f"{request_id}{rfq.supplier_id}".encode()).hexdigest()[:4], 16) % 12) / 100
        )
        for item, cs in zip(items, lines, strict=True):
            if not cs:
                continue
            c = cs[0]
            currency = c.currency
            total += (item.quantity or 0) * c.unit_price * wobble
            lead = max(lead, c.lead_time_days)
            moq_ok = moq_ok and (item.quantity or 0) >= c.moq
        if total == 0:
            continue
        out.append(
            add_offer(
                session,
                settings,
                request_id,
                rfq.supplier_id,
                round(total, 2),
                currency,
                lead,
                covered,
                moq_ok,
                source="demo-simulator",
            )
        )
    return out


def _days_available(req: CustomerRequest, today: date) -> int | None:
    needed = req.parsed.get("needed_by")
    return None if not needed else (date.fromisoformat(needed) - today).days


def _delivery_facts(session: Session, settings: Settings, supplier_id: int, today: date) -> dict:
    """Score from the supplier's delivery record, or the reason it cannot be used. Needs at least
    `delivery_history_min_orders` delivered orders that had a promised date; fewer say too little."""
    need = settings.delivery_history_min_orders
    perf = performance(session, supplier_id, today, min_orders=need)
    seen = perf["on_time"]["of"]
    if seen < need:
        return {
            "delivery_score": None,
            "delivery_note": f"delivery history not used: {seen} delivered order(s) with a promised date, "
            f"at least {need} needed",
        }
    return {
        "delivery_score": score_delivery_history(perf["on_time"]["pct"], perf["on_time_first"]["pct"]),
        "delivery_note": None,
    }


def score_request(
    session: Session, settings: Settings, request_id: int, weights: Weights, today: date | None = None
) -> list[dict]:
    req = get_request(session, request_id)
    today = today or date.today()
    # The weight of delivery history comes from Settings, not from the sliders on the page.
    weights = replace(weights, delivery_history=settings.weight_delivery_history)
    offers = list(session.scalars(select(Offer).where(Offer.request_id == request_id)))
    if not offers:
        raise PipelineError("there are no offers to compare yet")
    pairs, by_offer = [], {}
    for o in offers:
        sup = session.get(Supplier, o.supplier_id)
        basis = cost_for(session, settings, o, sup)
        landed = basis.cost_eur
        by_offer[o.id] = (o, sup, landed, basis)
        pairs.append(
            (
                OfferFacts(o.id, sup.id, landed, o.lead_time_days, o.covers_all_items, o.moq_ok),
                SupplierFacts(
                    sup.country,
                    sup.age_years,
                    sup.vat_verified,
                    sup.deals_count,
                    sup.framework_contract,
                    sup.payment_terms_days,
                    sup.warranty_months,
                    sup.sanctioned,
                    sup.flags,
                    **(_delivery_facts(session, settings, sup.id, today) if weights.delivery_history else {}),
                ),
            )
        )
    items = items_of(session, request_id)
    targets = {i.id: _median_target(session, i, settings) for i in items}
    target = target_total_eur(session, request_id, targets)
    results = score_offers(pairs, target, _days_available(req, today), weights)
    from app.pipeline.signals import for_request as article_signals  # signals imports this module

    seen = {o["offer_id"]: o["signals"] for o in article_signals(session, settings, request_id)["offers"]}
    out = []
    for r in results:
        o, sup, landed, basis = by_offer[r.offer_id]
        out.append(
            {
                "offer_id": o.id,
                "supplier": sup.name,
                "country": sup.country,
                "excluded": r.excluded,
                "total": r.total,
                "scores": {k: round(v, 1) for k, v in r.scores.items()},
                "flags": r.notes,
                "signals": seen.get(o.id, []),
                "offer_total": o.total_price,
                "currency": o.currency,
                "landed_cost_eur": round(landed, 2),
                "cost_source": basis.source,
                "cost_note": basis.note,
                "lead_time_days": o.lead_time_days,
                "offer_source": o.source,
                "valid_until": o.valid_until,
                "incoterm": o.incoterm,
                "incoterm_place": o.incoterm_place,
                "payment_days": o.payment_days,
                "term_flags": term_flags(session, o, today),
            }
        )
    return out


def _median_target(session: Session, item: RequestItem, settings: Settings) -> float | None:
    rows = list(session.scalars(select(MarketPrice).where(MarketPrice.request_item_id == item.id)))
    if not rows:
        return None
    vals = sorted(to_eur(r.unit_price, r.currency, settings) for r in rows)
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


# ---- Step 6: customer quote -------------------------------------------------------------------


def create_quote(
    session: Session,
    settings: Settings,
    request_id: int,
    offer_id: int,
    markup: float | None,
    currency: str,
    created_by: str,
) -> CustomerQuote:
    by = _need_person(created_by)
    req = get_request(session, request_id)
    offer = session.get(Offer, offer_id)
    if offer is None or offer.request_id != request_id:
        raise LookupError("offer not found for this request")
    sup = session.get(Supplier, offer.supplier_id)
    if sup.sanctioned or not offer.covers_all_items:
        raise PipelineError("this offer is excluded by a hard filter and cannot be quoted")
    markup = settings.default_markup if markup is None else markup
    if markup <= -1:
        raise PipelineError("markup must be greater than -100%")
    basis = cost_for(session, settings, offer, sup)
    cost_eur = basis.cost_eur
    price = convert(cost_eur * (1 + markup), "EUR", currency, settings)
    lang = _customer_language(req)
    subject, body, drafted_by = draft = quote_text(
        session,
        settings,
        lang,
        _lines(items_of(session, request_id)),
        price,
        currency,
        offer.lead_time_days,
        _ref(request_id),
    )
    quote = CustomerQuote(
        request_id=request_id,
        offer_id=offer_id,
        cost_eur=round(cost_eur, 2),
        cost_basis=basis.source,
        cost_breakdown=basis.breakdown | ({"note": basis.note} if basis.note else {}),
        markup=markup,
        currency=currency,
        price=round(price, 2),
        language=lang,
        subject=subject,
        body=body,
        drafted_by=drafted_by,
        template_body=draft.template,
        vat_rate=STANDARD_VAT if settings.company_vat_payer else None,
    )
    session.add(quote)
    session.add(
        PriceEvent(
            request_id=request_id,
            kind="supplier_cost",
            amount=round(cost_eur, 2),
            currency="EUR",
            actor="system",
        )
    )
    session.add(
        PriceEvent(
            request_id=request_id,
            kind="quote_draft",
            amount=round(price, 2),
            currency=currency,
            actor="human",
            actor_id=by,
        )
    )
    session.commit()
    return quote


def decide_quote(
    session: Session, sender: MailSender, quote_id: int, approve: bool, decided_by: str
) -> CustomerQuote:
    by = _need_person(decided_by)
    quote = session.get(CustomerQuote, quote_id)
    if quote is None:
        raise LookupError("quote not found")
    if quote.status != "draft":
        raise PipelineError(f"this quote is already {quote.status}")
    req = get_request(session, quote.request_id)
    claim_draft(session, CustomerQuote, quote_id)
    session.refresh(quote)
    if approve:
        files: tuple[Attachment, ...] = ()
        if not pdf_missing(sender.settings):
            try:
                content = quote_pdf.build(session, sender.settings, quote)
            except Exception:
                release_draft(session, quote)
                raise
            files = (Attachment(quote_pdf.filename(quote), content),)
        quote.sent_to = send_claimed(
            session,
            sender,
            quote,
            OutboundMail(req.sender, quote.subject, quote.body, approved_by=by, attachments=files),
        )
        for f in files:
            session.add(QuoteFile(quote_id=quote.id, filename=f.filename, content=f.content))
        quote.status = "sent"
        session.add(
            PriceEvent(
                request_id=quote.request_id,
                kind="quote_sent",
                amount=quote.price,
                currency=quote.currency,
                actor="human",
                actor_id=by,
            )
        )
    else:
        quote.status = "rejected"
    quote.decided_by, quote.decided_at = by, datetime.now(UTC)
    _audit(session, "human", by, "quote.approved" if approve else "quote.rejected", quote_id=quote_id)
    session.commit()
    return quote


# ---- Step 7: outcome ----------------------------------------------------------------------------


def record_outcome(
    session: Session,
    quote_id: int,
    kind: str,
    price: float | None,
    currency: str | None,
    reason: str | None,
    confirmed_by: str,
) -> Outcome:
    by = _need_person(confirmed_by)
    if kind not in ("accepted", "counter", "rejected", "silence"):
        raise PipelineError("outcome must be accepted, counter, rejected or silence")
    quote = session.get(CustomerQuote, quote_id)
    if quote is None:
        raise LookupError("quote not found")
    if quote.status != "sent":
        raise PipelineError("an outcome can only be recorded for a quote that was sent")
    if kind == "counter" and price is None:
        raise PipelineError("a counter-offer needs the price the customer named")
    if price is not None and not 0 < price <= MAX_TOTAL:
        raise PipelineError("the price the customer named must be above zero")
    if currency and currency not in CURRENCIES:
        raise PipelineError(f"the currency must be one of {', '.join(CURRENCIES)}")
    outcome = Outcome(
        quote_id=quote_id,
        kind=kind,
        price=price,
        currency=currency or (quote.currency if price else None),
        reason=reason,
        confirmed_by=by,
    )
    session.add(outcome)
    if price is not None:
        session.add(
            PriceEvent(
                request_id=quote.request_id,
                kind=f"client_{kind}",
                amount=price,
                currency=outcome.currency,
                actor="client",
                actor_id=None,
            )
        )
    _audit(session, "human", by, "outcome.recorded", quote_id=quote_id, kind=kind)
    session.commit()
    return outcome


# ---- Step 8: purchase order and invoice request -----------------------------------------------------


class SecondPersonNeeded(PipelineError):
    """The order meets a risk rule: a different person has to confirm it before it is created."""


def create_po(
    session: Session,
    sender: MailSender,
    settings: Settings,
    request_id: int,
    approved_by: str,
    second_by: str | None = None,
    accept_expired: bool = False,
) -> PurchaseOrder:
    """accept_expired: the person says the supplier confirmed that an expired offer still holds. It is
    recorded with their name, so a second person's confirmation later does not ask for it again."""
    by = _need_person(approved_by)
    if second_by is not None and _need_person(second_by).casefold() == by.casefold():
        raise PipelineError("a different person has to confirm: the first approver cannot be the second")
    quote = session.scalar(
        select(CustomerQuote)
        .where(CustomerQuote.request_id == request_id, CustomerQuote.status == "sent")
        .order_by(CustomerQuote.id.desc())
    )
    if quote is None:
        raise PipelineError("no quote has been sent to the customer")
    outcome = session.scalar(select(Outcome).where(Outcome.quote_id == quote.id).order_by(Outcome.id.desc()))
    if outcome is None or outcome.kind != "accepted":
        raise PipelineError(
            "the customer has not accepted: a purchase order is only created after their decision"
        )
    if active_order(session, request_id) is not None:
        raise PipelineError("a purchase order already exists for this request")
    offer = session.get(Offer, quote.offer_id)
    sup = session.get(Supplier, offer.supplier_id)
    if sup.sanctioned:  # it may have been marked after the quote was made
        raise PipelineError(f"{sup.name} is marked sanctioned: no order can be placed with this supplier")
    if offer.valid_until is not None and offer.valid_until < date.today():
        if accept_expired:
            _audit(
                session,
                "human",
                by,
                "offer.expired_accepted",
                offer_id=offer.id,
                valid_until=offer.valid_until.isoformat(),
            )
        elif not _expired_accepted(session, offer):
            raise PipelineError(
                f"the supplier's offer expired on {offer.valid_until.isoformat()}: "
                "ask the supplier whether the price still holds, then confirm that here"
            )
    basis = cost_for(session, settings, offer, sup)
    cost_eur = basis.cost_eur
    agreed = outcome.price if outcome.price is not None else quote.price
    agreed_eur = to_eur(agreed, outcome.currency or quote.currency, settings)
    checks = {
        "within_po_limit": cost_eur <= settings.po_budget_limit_eur,
        "po_limit_eur": settings.po_budget_limit_eur,
        "cost_eur": round(cost_eur, 2),
        "cost_source": basis.source,
        "agreed_price_eur": round(agreed_eur, 2),
        "not_below_cost": agreed_eur >= cost_eur,
    }
    failed = [k for k in ("within_po_limit", "not_below_cost") if not checks[k]]
    if failed:
        raise PipelineError(f"budget check failed: {', '.join(failed)} ({checks})")
    held = legal_blocker(session, request_id)
    if held:
        raise PipelineError(f"legal sign-off is required: {held}")
    risks = second.assess(session, settings, request_id, sup, cost_eur)
    if risks and second_by is None:
        second.ask(session, request_id, by, risks)
        reasons = "; ".join(r["text"] for r in risks)
        raise SecondPersonNeeded(f"a second person has to confirm this order: {reasons}")
    po = PurchaseOrder(
        request_id=request_id,
        offer_id=offer.id,
        supplier_id=sup.id,
        total_eur=round(cost_eur, 2),
        budget_checks=checks,
        status="sent",
        approved_by=by,
        second_by=second_by.strip() if second_by else None,
    )
    session.add(po)
    try:
        session.flush()  # a second order for the same request fails here, before any mail is sent
    except IntegrityError as exc:
        session.rollback()
        raise PipelineError("a purchase order already exists for this request") from exc
    _start_delivery(session, po, offer, date.today(), by)
    doc = order_doc.build(session, request_id, offer, sup, date.today(), po.id)
    files = order_doc.files(settings, doc)
    po.letter_subject, po.letter_body = po_letter(doc, bool(files), sign=signature(settings))
    for kind, (name, content) in files.items():
        session.add(OrderFile(order_id=po.id, kind=kind, filename=name, content=content))
    session.flush()
    attachments = tuple(
        Attachment(name, content, order_doc.MIME[kind].partition("/")[2])
        for kind, (name, content) in files.items()
    )
    sender.send(
        OutboundMail(sup.email, po.letter_subject, po.letter_body, approved_by=by, attachments=attachments)
    )
    _audit(
        session,
        "human",
        by,
        "po.approved",
        request_id=request_id,
        checks=checks,
        second_by=po.second_by,
        risks=risks,
    )
    session.commit()
    return po


def preview_order(session: Session, settings: Settings, request_id: int) -> bytes:
    """The order PDF as it would go out now, from the offer behind the last quote sent. Nothing is saved."""
    quote = session.scalar(
        select(CustomerQuote)
        .where(CustomerQuote.request_id == request_id, CustomerQuote.status == "sent")
        .order_by(CustomerQuote.id.desc())
    )
    if quote is None:
        raise PipelineError("no quote has been sent to the customer")
    if missing := pdf_missing(settings):
        raise ValueError(f"enter your company's details in Settings first: {', '.join(missing)}")
    offer = session.get(Offer, quote.offer_id)
    doc = order_doc.build(session, request_id, offer, session.get(Supplier, offer.supplier_id), date.today())
    return order_doc.render_pdf(settings, doc)


def active_order(session: Session, request_id: int) -> PurchaseOrder | None:
    """The order in force on a request. A cancelled one stays on record and makes room for a new one."""
    return session.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.request_id == request_id, PurchaseOrder.delivery_status != "cancelled"
        )
    )


def _expired_accepted(session: Session, offer: Offer) -> bool:
    rows = session.scalars(select(AuditLog).where(AuditLog.action == "offer.expired_accepted"))
    until = offer.valid_until.isoformat()
    return any(r.payload.get("offer_id") == offer.id and r.payload.get("valid_until") == until for r in rows)


def order_risks(session: Session, settings: Settings, request_id: int) -> dict:
    """What would make this order need a second person, before anyone approves it."""
    quote = session.scalar(
        select(CustomerQuote)
        .where(CustomerQuote.request_id == request_id, CustomerQuote.status == "sent")
        .order_by(CustomerQuote.id.desc())
    )
    pending = second.pending_for(session, request_id)
    out = {"risks": [], "pending": second.view(pending) if pending else None}
    if quote is None:
        return out
    offer = session.get(Offer, quote.offer_id)
    sup = session.get(Supplier, offer.supplier_id)
    cost_eur = cost_for(session, settings, offer, sup).cost_eur
    out["risks"] = second.assess(session, settings, request_id, sup, cost_eur)
    return out


def decide_second(
    session: Session,
    sender: MailSender,
    settings: Settings,
    request_id: int,
    decided_by: str,
    approve: bool,
    comment: str = "",
) -> PurchaseOrder | dict:
    """A different person confirms or rejects an order that needs two. Confirming creates the order, with the
    first approver as the one who approved it and this person as the second."""
    by = _need_person(decided_by)
    row = second.pending_for(session, request_id)
    if row is None:
        raise LookupError("no order is waiting for a second person on this request")
    if by.casefold() == row.requested_by.casefold():
        raise PipelineError("a different person has to decide: the one who approved first cannot confirm")
    comment = comment.strip()
    if not approve:
        if len(comment) < 3:
            raise ValueError("say why it is rejected")
        row.status, row.decided_by, row.decided_at = "rejected", by, datetime.now(UTC)
        row.comment = comment[:300]
        _audit(session, "human", by, "po.second_rejected", request_id=request_id, first=row.requested_by)
        session.commit()
        return second.view(row)
    po = create_po(session, sender, settings, request_id, row.requested_by, second_by=by)
    row.status, row.decided_by, row.decided_at = "confirmed", by, datetime.now(UTC)
    row.comment = comment[:300] or None
    _audit(session, "human", by, "po.second_confirmed", request_id=request_id, first=row.requested_by)
    session.commit()
    return po


def _start_delivery(session: Session, po: PurchaseOrder, offer: Offer, today: date, by: str) -> None:
    """Give a new order its first date: the order date plus the offer's lead time. It is a calculation."""
    po.promised_date = today + timedelta(days=offer.lead_time_days)
    po.delivery_status = "ordered"
    session.add(
        DeliveryEvent(
            order_id=po.id,
            kind="promised_date",
            old_value=None,
            new_value=po.promised_date.isoformat(),
            reason=f"calculated from the offer's lead time of {offer.lead_time_days} days, not yet confirmed",
            changed_by=by,
        )
    )


def invoice_draft(session: Session, settings: Settings, po_id: int) -> dict:
    """The invoice-request letter as it would be sent, for a person to read and edit first."""
    po = session.get(PurchaseOrder, po_id)
    if po is None:
        raise LookupError("purchase order not found")
    sup = session.get(Supplier, po.supplier_id)
    offer = session.get(Offer, po.offer_id)
    subject, body, drafted_by = invoice_text(
        session,
        settings,
        pick_language(sup.languages),
        sup.name,
        _lines(items_of(session, po.request_id)),
        f"{offer.total_price:,.2f} {offer.currency}",
        _ref(po.request_id),
        order_doc.number_of(po),
    )
    return {"to": f"{sup.name} <{sup.email}>", "subject": subject, "body": body, "drafted_by": drafted_by}


def request_invoice(
    session: Session,
    sender: MailSender,
    po_id: int,
    approved_by: str,
    settings: Settings | None = None,
    subject: str | None = None,
    body: str | None = None,
) -> PurchaseOrder:
    by = _need_person(approved_by)
    po = session.get(PurchaseOrder, po_id)
    if po is None:
        raise LookupError("purchase order not found")
    if po.invoice_requested_by:
        raise PipelineError("the invoice has already been requested")
    sup = session.get(Supplier, po.supplier_id)
    if (subject is None) != (body is None):
        raise PipelineError("send the subject and the text together")
    if subject is None:
        draft = invoice_draft(session, settings or Settings(_env_file=None), po_id)
        subject, body = draft["subject"], draft["body"]
    if not (subject.strip() and body.strip()):
        raise PipelineError("the subject and the text of the letter cannot be empty")
    taken = session.execute(
        update(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.invoice_requested_by.is_(None))
        .values(invoice_requested_by=by, invoice_subject=subject, invoice_body=body)
    )
    session.commit()
    if taken.rowcount != 1:
        raise PipelineError("the invoice has already been requested")
    try:
        sender.send(OutboundMail(sup.email, subject, body, approved_by=by))
    except Exception:
        session.rollback()
        session.execute(
            update(PurchaseOrder)
            .where(PurchaseOrder.id == po_id)
            .values(invoice_requested_by=None, invoice_subject=None, invoice_body=None)
        )
        session.commit()
        raise
    session.refresh(po)
    _audit(session, "human", by, "invoice.requested", po_id=po_id)
    session.commit()
    return po


# ---- Where is this request? -----------------------------------------------------------------------------


def stage_of(session: Session, request_id: int) -> dict:
    req = get_request(session, request_id)
    q = lambda model: session.scalar(select(model).where(model.request_id == request_id).limit(1))  # noqa: E731
    rfqs = list(session.scalars(select(Rfq).where(Rfq.request_id == request_id)))
    quotes = list(session.scalars(select(CustomerQuote).where(CustomerQuote.request_id == request_id)))
    po = active_order(session, request_id)
    if req.status != "confirmed":
        stage, nxt = "intake", "a person confirms the parsed request"
    elif po is not None:
        stage, nxt = (
            ("invoice_requested", "done") if po.invoice_requested_by else ("ordered", "request the invoice")
        )
    elif quotes:
        sent = [x for x in quotes if x.status == "sent"]
        stage, nxt = (
            ("quote_sent", "record the customer's answer")
            if sent
            else ("quote_draft", "approve or reject the quote")
        )
    elif q(Offer) is not None:
        stage, nxt = "offers_in", "score offers and create the customer quote"
    elif any(r.status == "sent" for r in rfqs):
        stage, nxt = "rfq_sent", "enter supplier answers"
    elif rfqs:
        stage, nxt = "rfq_drafts", "approve or reject the supplier letters"
    elif q(ShortlistEntry) is not None:
        stage, nxt = "shortlisted", "draft supplier letters"
    else:
        stage, nxt = "confirmed", "run supplier and price discovery"
    return {"request_id": request_id, "stage": stage, "next": nxt}
