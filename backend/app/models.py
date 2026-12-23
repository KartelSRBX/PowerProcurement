from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# Who made a change. The plan requires every price change to record one of these.
ACTORS = ("system", "human", "client")


class AuditLog(Base):
    """Append-only record of decisions and changes (approvals, price changes, outcomes)."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


REQUEST_STATUSES = ("needs_review", "parsed", "not_request", "confirmed")


class CustomerRequest(Base):
    """One incoming email and what the model made of it (step 1)."""

    __tablename__ = "customer_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    message_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    sender: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(998), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    parsed: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    confirmed_by: Mapped[str | None] = mapped_column(String(128))
    # Urgency, set by a person: a flag, and by when the customer has to be answered with a quote
    urgent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    respond_by: Mapped[date | None] = mapped_column(Date)
    urgency_note: Mapped[str | None] = mapped_column(String(300))
    urgency_by: Mapped[str | None] = mapped_column(String(128))


# ---- Suppliers, prices, and the rest of the pipeline (synthetic data in the demo) ----


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    categories: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    languages: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    age_years: Mapped[int] = mapped_column(Integer, nullable=False)
    vat_verified: Mapped[bool] = mapped_column(Boolean, nullable=False)
    deals_count: Mapped[int] = mapped_column(Integer, nullable=False)
    framework_contract: Mapped[bool] = mapped_column(Boolean, nullable=False)
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False)
    warranty_months: Mapped[int] = mapped_column(Integer, nullable=False)
    sanctioned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Manual flags set by a person: label, criterion (reliability or external_risk), penalty points
    flags: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    # Profile (filled by people or an import; every field is optional)
    brands: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    product_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    # brand -> vendor | distributor | sub_distributor | reseller
    brand_tiers: Mapped[dict[str, str]] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    stock_delivery_days: Mapped[int | None] = mapped_column(Integer)
    payment_type: Mapped[str | None] = mapped_column(
        String(32)
    )  # prepayment | on_delivery | deferred | credit
    contract_note: Mapped[str | None] = mapped_column(String(300))
    # law on trade practices (food, household goods): None until a person says whether the supplier is covered
    trade_law_covered: Mapped[bool | None] = mapped_column(Boolean)
    contract_signed_on: Mapped[date | None] = mapped_column(Date)
    contract_ends_on: Mapped[date | None] = mapped_column(Date)  # None: no end date
    has_credit_line: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    credit_line_note: Mapped[str | None] = mapped_column(String(300))
    rebates: Mapped[str | None] = mapped_column(String(300))
    partner_status: Mapped[str | None] = mapped_column(String(16))  # new | approved | preferred | on_hold
    website: Mapped[str | None] = mapped_column(String(300))
    # brands the manufacturer has authorized this supplier to sell, as a person recorded them
    authorized_brands: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    tax_id: Mapped[str | None] = mapped_column(String(40))  # company tax / registration number, as typed


class CatalogPrice(Base):
    """A supplier's price list line. In the demo it doubles as the price source."""

    __tablename__ = "catalog_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    keyword: Mapped[str] = mapped_column(String(100), nullable=False)  # lowercase, matched in item text
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    moq: Mapped[int] = mapped_column(Integer, nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="synthetic-catalog")


class RequestItem(Base):
    __tablename__ = "request_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(32))


class ShortlistEntry(Base):
    __tablename__ = "shortlist"
    __table_args__ = (UniqueConstraint("request_id", "supplier_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    covered_items: Mapped[int] = mapped_column(Integer, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)


class MarketPrice(Base):
    """One price observation for one item. Always carries its source, time, currency, MOQ and validity."""

    __tablename__ = "market_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_item_id: Mapped[int] = mapped_column(ForeignKey("request_items.id"), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    moq: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Rfq(Base):
    """A letter to one supplier. Nothing is sent until a named person approves it."""

    __tablename__ = "rfqs"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    edited_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    template_body: Mapped[str | None] = mapped_column(
        Text
    )  # what the plain template gives for the same facts
    sent_to: Mapped[str | None] = mapped_column(String(32))
    drafted_by: Mapped[str] = mapped_column(
        String(120), nullable=False, default="template", server_default="template"
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Offer(Base):
    """A supplier's answer, entered as structured data (extraction by AI comes later)."""

    __tablename__ = "offers"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    total_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    covers_all_items: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    moq_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # "manual" | "demo-simulator"
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # terms that make offers comparable; all optional because a supplier may not state them
    valid_until: Mapped[date | None] = mapped_column(Date)
    incoterm: Mapped[str | None] = mapped_column(String(3))
    incoterm_place: Mapped[str | None] = mapped_column(String(120))
    payment_days: Mapped[int | None] = mapped_column(Integer)


class OfferLine(Base):
    """What a supplier quoted for one requested item: the unit price and, if stated, the smallest order."""

    __tablename__ = "offer_lines"
    __table_args__ = (UniqueConstraint("offer_id", "item_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey("request_items.id"), nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)  # in the offer's currency
    moq: Mapped[float | None] = mapped_column(Float)


class CustomerQuote(Base):
    __tablename__ = "customer_quotes"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), nullable=False)
    cost_eur: Mapped[float] = mapped_column(Float, nullable=False)
    markup: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    edited_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    template_body: Mapped[str | None] = mapped_column(
        Text
    )  # what the plain template gives for the same facts
    sent_to: Mapped[str | None] = mapped_column(String(32))
    drafted_by: Mapped[str] = mapped_column(
        String(120), nullable=False, default="template", server_default="template"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # where cost_eur came from: "calculation" (a saved landed-cost calculation) or "flat estimate"
    cost_basis: Mapped[str] = mapped_column(
        String(16), nullable=False, default="flat estimate", server_default="flat estimate"
    )
    cost_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # percent of VAT the quote PDF adds to the price; empty = the seller does not charge VAT
    vat_rate: Mapped[float | None] = mapped_column(Float)


class QuoteFile(Base):
    """The PDF that went out with a quote, kept exactly as the customer received it."""

    __tablename__ = "quote_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("customer_quotes.id"), unique=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OfferCost(Base):
    """A person's landed-cost calculation for one offer: the inputs as entered and the result as computed.
    Scoring and quotes use it when it is complete and still matches the offer; otherwise the flat estimate."""

    __tablename__ = "offer_costs"

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), unique=True, nullable=False)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    goods_eur: Mapped[float] = mapped_column(Float, nullable=False)
    landed_cost_eur: Mapped[float] = mapped_column(Float, nullable=False)
    complete: Mapped[bool] = mapped_column(Boolean, nullable=False)
    saved_by: Mapped[str] = mapped_column(String(128), nullable=False)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PriceEvent(Base):
    """Every price that appears in a deal, with who set it: system, human or client."""

    __tablename__ = "price_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(128))


class Outcome(Base):
    __tablename__ = "outcomes"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("customer_quotes.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # accepted|counter|rejected|silence
    price: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(3))
    reason: Mapped[str | None] = mapped_column(String(500))
    confirmed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        # One order in force per request; a cancelled one stays on record.
        Index(
            "uq_purchase_orders_active_request",
            "request_id",
            unique=True,
            postgresql_where=text("delivery_status <> 'cancelled'"),
            sqlite_where=text("delivery_status <> 'cancelled'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    total_eur: Mapped[float] = mapped_column(Float, nullable=False)
    budget_checks: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="sent")
    approved_by: Mapped[str] = mapped_column(String(128), nullable=False)
    second_by: Mapped[str | None] = mapped_column(String(128))  # the second person, when the risk rules asked
    invoice_requested_by: Mapped[str | None] = mapped_column(String(128))
    # the two letters as they were sent; empty for orders placed before they were kept
    letter_subject: Mapped[str | None] = mapped_column(String(998))
    letter_body: Mapped[str | None] = mapped_column(Text)
    invoice_subject: Mapped[str | None] = mapped_column(String(998))
    invoice_body: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # delivery record: when the supplier is expected to deliver, and where the goods are
    promised_date: Mapped[date | None] = mapped_column(Date)
    delivery_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ordered", server_default="ordered"
    )
    delivered_date: Mapped[date | None] = mapped_column(Date)


class OrderFile(Base):
    """The documents that went out with an order, kept exactly as the supplier received them."""

    __tablename__ = "order_files"
    __table_args__ = (UniqueConstraint("order_id", "kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # pdf | xlsx
    filename: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeliveryEvent(Base):
    """Every change to an order's delivery record, with who made it and why. Append-only."""

    __tablename__ = "delivery_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # "promised_date" | "status" | "delivered_date"
    old_value: Mapped[str | None] = mapped_column(String(40))
    new_value: Mapped[str | None] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    changed_by: Mapped[str] = mapped_column(String(128), nullable=False)


class SupplierInvoice(Base):
    """The invoice a supplier sent for an order, as a person entered it. One per order. The comparison with
    the order is computed when it is read; only a person's acceptance is stored."""

    __tablename__ = "supplier_invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), nullable=False, unique=True)
    number: Mapped[str] = mapped_column(String(64), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    total_net: Mapped[float] = mapped_column(Float, nullable=False)  # goods, without VAT
    vat_amount: Mapped[float | None] = mapped_column(Float)
    lines: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)  # [{item_id, quantity, unit_price}]
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    entered_by: Mapped[str] = mapped_column(String(128), nullable=False)
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    accepted_by: Mapped[str | None] = mapped_column(String(128))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accept_reason: Mapped[str | None] = mapped_column(String(300))


class SavingsBaseline(Base):
    """What an order would have cost without the buyer's work, and on what basis a named person said so.
    The amount is kept as it was when set, so later offers or prices do not rewrite the ledger."""

    __tablename__ = "savings_baselines"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), nullable=False, unique=True)
    basis: Mapped[str] = mapped_column(String(16), nullable=False)  # highest_offer | target_price | manual
    amount_eur: Mapped[float] = mapped_column(Float, nullable=False)  # goods, without VAT
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    set_by: Mapped[str] = mapped_column(String(128), nullable=False)
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    """A person who can sign in. The name is the one written into every log line when sign-in is on, so it
    is unique and is what a person was already typing in the old "name at the top" mode."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    roles: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    failed_logins: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuthSession(Base):
    """A sign-in. Only a hash of the token is kept, so a copy of the database holds no usable session."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SupplierScreening(Base):
    """A record that a person checked the supplier against a named sanctions or watch list on a date. The app
    downloads no list and decides nothing: it keeps who looked, where, when and what they found."""

    __tablename__ = "supplier_screenings"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False, index=True)
    checked_on: Mapped[date] = mapped_column(Date, nullable=False)
    list_name: Mapped[str] = mapped_column(String(160), nullable=False)
    result: Mapped[str] = mapped_column(String(12), nullable=False)  # clear | match | unclear
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    checked_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SupplierCompliance(Base):
    """Per supplier: how often it is re-checked, an optional date set by a person, and who owns it in the end
    (the beneficiary), as a person recorded it with the source."""

    __tablename__ = "supplier_compliance"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False, unique=True)
    period_months: Mapped[int | None] = mapped_column(Integer)  # None: the default from Settings
    next_check_on: Mapped[date | None] = mapped_column(Date)  # None: counted from the last screening
    beneficial_owners: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    beneficial_source: Mapped[str | None] = mapped_column(String(24))
    beneficial_note: Mapped[str | None] = mapped_column(String(300))
    beneficial_on: Mapped[date | None] = mapped_column(Date)
    beneficial_by: Mapped[str | None] = mapped_column(String(128))


class SupplierDuplicateReview(Base):
    """A person's verdict on a pair of suppliers the finder put side by side: different companies, or the
    same one. The signals seen at the time are kept, so a new signal brings the pair back for another look."""

    __tablename__ = "supplier_duplicate_reviews"
    __table_args__ = (UniqueConstraint("supplier_a_id", "supplier_b_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_a_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)  # the smaller id
    supplier_b_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    verdict: Mapped[str] = mapped_column(String(12), nullable=False)  # different | same
    note: Mapped[str] = mapped_column(String(300), nullable=False)
    signals: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reviewed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SupplierBankAccount(Base):
    """The bank account a supplier is paid into, as last approved by a second person. Encrypted at rest;
    the hash lets two suppliers with the same account be found without opening it."""

    __tablename__ = "supplier_bank_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False, unique=True)
    account_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    account_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # iban | domestic
    holder: Mapped[str] = mapped_column(String(200), nullable=False)
    bank_name: Mapped[str | None] = mapped_column(String(200))
    swift: Mapped[str | None] = mapped_column(String(11))
    change_id: Mapped[int] = mapped_column(Integer, nullable=False)  # the approved proposal that set it
    confirmed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SupplierBankChange(Base):
    """A proposal to set or change a supplier's bank account. One person proposes with a record of the call
    that confirmed it; a different person approves or rejects it. Nothing changes until it is approved."""

    __tablename__ = "supplier_bank_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    account_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    account_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    holder: Mapped[str] = mapped_column(String(200), nullable=False)
    bank_name: Mapped[str | None] = mapped_column(String(200))
    swift: Mapped[str | None] = mapped_column(String(11))
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    proposed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    proposed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    callback_by: Mapped[str] = mapped_column(String(128), nullable=False)
    callback_person: Mapped[str] = mapped_column(String(200), nullable=False)  # who at the supplier confirmed
    callback_source: Mapped[str] = mapped_column(
        String(24), nullable=False
    )  # where the number called came from
    callback_on: Mapped[date] = mapped_column(Date, nullable=False)
    callback_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_comment: Mapped[str | None] = mapped_column(String(300))


class ArticleRecord(Base):
    """What a person knows about an article: its manufacturer and whether it is end of life. Identified by an
    article key (part number, else description), because there is no article master table."""

    __tablename__ = "article_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(100))
    eol: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    eol_since: Mapped[date | None] = mapped_column(Date)
    eol_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    set_by: Mapped[str] = mapped_column(String(128), nullable=False)
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ArticleAlternate(Base):
    """A link a person made between two articles: a replacement (the second takes over from the first) or an
    equivalent (either can stand in for the other)."""

    __tablename__ = "article_alternates"
    __table_args__ = (UniqueConstraint("key", "alternate_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    alternate_key: Mapped[str] = mapped_column(String(200), nullable=False)
    alternate_label: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # replacement | equivalent
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    set_by: Mapped[str] = mapped_column(String(128), nullable=False)
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InboxEmail(Base):
    """A raw inbound email as it arrived, before (or without) AI parsing. Linked to a request
    by message_id once one exists."""

    __tablename__ = "inbox_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    sender: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(998), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # imap | eml | demo
    # where the mail was sent by app.intake.routing: customer | supplier | unattached (null = not routed yet)
    route: Mapped[str | None] = mapped_column(String(16))
    route_request_id: Mapped[int | None] = mapped_column(ForeignKey("customer_requests.id"))
    route_supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    route_reason: Mapped[str | None] = mapped_column(String(300))
    routed_by: Mapped[str | None] = mapped_column(String(128))  # "auto" or the person who attached it
    reply_id: Mapped[int | None] = mapped_column(
        ForeignKey("supplier_replies.id")
    )  # set once a person had it read


class QuoteHistory(Base):
    """One past customer quote with its outcome, for markup analytics. Rows come from a synthetic
    generator or an import; quotes made in this system are read from customer_quotes/outcomes."""

    __tablename__ = "quote_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer: Mapped[str] = mapped_column(String(320), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    cost_eur: Mapped[float] = mapped_column(Float, nullable=False)
    markup: Mapped[float] = mapped_column(Float, nullable=False)
    price_eur: Mapped[float] = mapped_column(Float, nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)  # accepted|counter|rejected|silence
    counter_price_eur: Mapped[float | None] = mapped_column(Float)
    quoted_at: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # synthetic | import


class AppSetting(Base):
    """A setting saved from the Settings tab. Secret values are stored encrypted."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    secret: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by: Mapped[str] = mapped_column(String(128), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FxRate(Base):
    """One fetched exchange-rate snapshot (units per 1 EUR), kept so a past quote can be explained."""

    __tablename__ = "fx_rates"

    id: Mapped[int] = mapped_column(primary_key=True)
    rate_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # nbs
    rsd_per_eur: Mapped[float] = mapped_column(Float, nullable=False)
    usd_per_eur: Mapped[float] = mapped_column(Float, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SupplierDiscount(Base):
    """A discount a supplier gives on one brand, in words (for example "5% from 100 pcs")."""

    __tablename__ = "supplier_discounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    brand: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)


class SupplierCheck(Base):
    """One due-diligence check of a supplier. The newest one is the supplier's current status."""

    __tablename__ = "supplier_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    result: Mapped[str] = mapped_column(String(16), nullable=False)  # working | not_working | under_review
    checked_by: Mapped[str] = mapped_column(String(128), nullable=False)
    contact_details: Mapped[str | None] = mapped_column(String(300))
    note: Mapped[str | None] = mapped_column(String(500))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class VaultEntry(Base):
    """A login for a supplier portal or another resource. Login and password are stored encrypted."""

    __tablename__ = "vault_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    site_url: Mapped[str | None] = mapped_column(String(300))
    login_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    comments: Mapped[str | None] = mapped_column(String(500))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    updated_by: Mapped[str] = mapped_column(String(128), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class VaultRequest(Base):
    """A request to see one entry's login and password. A second person approves it; it can be used once."""

    __tablename__ = "vault_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("vault_entries.id"), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    decision_comment: Mapped[str | None] = mapped_column(String(300))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class VaultLog(Base):
    """Append-only: who opened the vault, saw a secret, added, changed or removed an entry."""

    __tablename__ = "vault_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    event: Mapped[str] = mapped_column(String(24), nullable=False)
    person: Mapped[str] = mapped_column(String(128), nullable=False)
    entry_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str | None] = mapped_column(String(300))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SupplierReply(Base):
    """A supplier's answer as text, what was read from it, and the offer a person confirmed from it."""

    __tablename__ = "supplier_replies"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    missing: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    read_by: Mapped[str] = mapped_column(String(120), nullable=False)  # model name or "manual"
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="extracted"
    )  # extracted|confirmed
    entered_by: Mapped[str] = mapped_column(String(128), nullable=False)
    offer_id: Mapped[int | None] = mapped_column(ForeignKey("offers.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Letter(Base):
    """Any other outgoing letter (follow-up or delivery question to a supplier, reminder or order
    confirmation to a customer). Same rule as
    every letter: nothing is sent until a named person approves it."""

    __tablename__ = "letters"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # followup|reminder|confirmation|delivery
    order_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id"))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    to_email: Mapped[str] = mapped_column(String(320), nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    drafted_by: Mapped[str] = mapped_column(String(120), nullable=False, default="template")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    edited_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    template_body: Mapped[str | None] = mapped_column(
        Text
    )  # what the plain template gives for the same facts
    sent_to: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExternalTask(Base):
    """One task of the work plan for a request, as it exists in the task system (Bitrix24) or only here
    (Excel mode). `key` is the template step it came from; the remote system owns the status."""

    __tablename__ = "external_tasks"
    __table_args__ = (UniqueConstraint("request_id", "key", name="uq_external_tasks_request_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_key: Mapped[str | None] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(16), nullable=False)  # bitrix | demo | excel
    external_id: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    role: Mapped[str | None] = mapped_column(String(64))
    creator_id: Mapped[str | None] = mapped_column(String(64))
    responsible_id: Mapped[str | None] = mapped_column(String(64))
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_status: Mapped[str | None] = mapped_column(String(64))
    stage_id: Mapped[str | None] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="todo")
    url: Mapped[str | None] = mapped_column(String(500))
    remote: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExternalTaskEvent(Base):
    """What changed in a task and when: the task's progression. Written by sync, import or a person."""

    __tablename__ = "external_task_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("external_tasks.id"), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # state|responsible|deadline|title
    old: Mapped[str | None] = mapped_column(String(300))
    new: Mapped[str | None] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # sync|excel|person|demo
    actor: Mapped[str | None] = mapped_column(String(128))


class LegalSource(Base):
    """One legal act (directive, regulation, convention, national law) the contract review can cite.
    The catalogue is seeded from code; `status` says whether its text has been loaded."""

    __tablename__ = "legal_sources"

    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    jurisdiction: Mapped[str] = mapped_column(String(8), nullable=False)  # EU | INT | RS | CN | AE
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    short: Mapped[str] = mapped_column(String(80), nullable=False)
    ref: Mapped[str | None] = mapped_column(String(80))  # CELEX number or official reference
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    topics: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    fetch: Mapped[str] = mapped_column(String(12), nullable=False, default="manual")  # eurlex | url | manual
    source_url: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="not_loaded")
    loaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    loaded_by: Mapped[str | None] = mapped_column(String(128))
    text_hash: Mapped[str | None] = mapped_column(String(64))
    provision_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class LegalProvision(Base):
    """One article of a loaded act."""

    __tablename__ = "legal_provisions"
    __table_args__ = (UniqueConstraint("source_key", "number", name="uq_legal_provision_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_key: Mapped[str] = mapped_column(ForeignKey("legal_sources.key"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    number: Mapped[str] = mapped_column(String(24), nullable=False)
    heading: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False)


class LegalIncoterm(Base):
    """An Incoterms rule as structured data (our own wording, not the ICC text)."""

    __tablename__ = "legal_incoterms"

    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    version: Mapped[str] = mapped_column(String(8), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class LegalRule(Base):
    """One check of the playbook. Thresholds in `params` are the company's, editable in the interface."""

    __tablename__ = "legal_rules"

    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    clause_type: Mapped[str] = mapped_column(String(32), nullable=False)
    role: Mapped[str] = mapped_column(String(8), nullable=False, default="both")  # both | buy | sell
    severity: Mapped[str] = mapped_column(String(8), nullable=False)  # red | yellow | info
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    risk: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggest: Mapped[str] = mapped_column(Text, nullable=False, default="")
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    draft: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by: Mapped[str | None] = mapped_column(String(128))


class Contract(Base):
    """A contract a person uploaded for review. The text stays in this database."""

    __tablename__ = "contracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(8), nullable=False)  # buy: we buy | sell: we sell
    request_id: Mapped[int | None] = mapped_column(ForeignKey("customer_requests.id"), index=True)
    filename: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ai_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_model: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="uploaded")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    analysed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date)


class ContractClause(Base):
    __tablename__ = "contract_clauses"

    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    heading: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    clause_type: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    facts: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class ContractFinding(Base):
    """One remark on a contract: where, how serious, what it risks, what to ask for, and which norm."""

    __tablename__ = "contract_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), nullable=False, index=True)
    clause_id: Mapped[int | None] = mapped_column(ForeignKey("contract_clauses.id"))
    rule_key: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggest: Mapped[str] = mapped_column(Text, nullable=False, default="")
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    by: Mapped[str] = mapped_column(String(8), nullable=False, default="rules")  # rules | ai
    state: Mapped[str] = mapped_column(String(12), nullable=False, default="open")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")


class DutyRate(Base):
    """One line of a customs tariff: the general duty and the rates under trade agreements, as printed.
    The rows are loaded from the official tariff by a person; nothing here is typed in from memory."""

    __tablename__ = "duty_rates"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)  # 10 digits, no spaces
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    heading: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    unit: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    mfn_rate: Mapped[float | None] = mapped_column(Float)  # general duty, percent of customs value
    mfn_text: Mapped[str] = mapped_column(String(200), nullable=False, default="")  # the cell as printed
    # partner -> percent, or the printed text when it is not a plain number (a table reference, a minimum)
    agreements: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    has_exceptions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(200), nullable=False)  # which tariff this row came from
    rate_date: Mapped[date | None] = mapped_column(Date)  # the date the rates are valid from
    imported_by: Mapped[str] = mapped_column(String(128), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SecondApproval(Base):
    """A purchase order that the risk rules say needs a second person. The first approver asks, a different
    person confirms or rejects; only a confirmation creates the order. One row per ask."""

    __tablename__ = "second_approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"), nullable=False, index=True)
    risks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    requested_by: Mapped[str] = mapped_column(String(128), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    decided_by: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(String(300))


class ChecklistProgress(Base):
    """Where a person stands on one line of a checklist: to do, done, or not applicable to us."""

    __tablename__ = "checklist_progress"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    set_by: Mapped[str] = mapped_column(String(128), nullable=False)
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AiUsage(Base):
    """One answered AI call: what kind of work it was and how many tokens it took, not what was read."""

    __tablename__ = "ai_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    prompt: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    is_document: Mapped[bool] = mapped_column(nullable=False)
    input_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
