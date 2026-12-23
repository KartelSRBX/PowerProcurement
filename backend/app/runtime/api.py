from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import usage
from app.company import pdf_missing, valid_pib
from app.config import Settings, get_settings
from app.db import get_session
from app.mail.sender import MailSender, OutboundMail, SendFailed, SendRefused, address_of, config_problem
from app.models import AuditLog
from app.runtime import fx, store

router = APIRouter(prefix="/settings", tags=["settings"])

# Replaced in tests; given the key, model and a short prompt it returns a one-line result.
KEY_PREFIX = "sk-ant-"


class AiIn(BaseModel):
    changed_by: str
    provider: str
    model: str
    api_key: str | None = None  # empty or missing keeps the saved key
    clear_key: bool = False


class AiLimitIn(BaseModel):
    changed_by: str
    monthly_documents: int = Field(ge=0, le=1_000_000)


class FxIn(BaseModel):
    changed_by: str
    source: str
    rsd_per_eur: float | None = None
    usd_per_eur: float | None = None


class ScoringIn(BaseModel):
    changed_by: str
    delivery_history_weight: int = Field(ge=0, le=100)
    delivery_history_min_orders: int = Field(ge=2, le=50)


class InvoicesIn(BaseModel):
    changed_by: str
    tolerance_pct: float = Field(ge=0, le=20)


class SignalsIn(BaseModel):
    changed_by: str
    price_rise_pct: float = Field(ge=0, le=500)
    lead_rise_pct: float = Field(ge=0, le=1000)
    lead_rise_days: int = Field(ge=0, le=365)


class RechecksIn(BaseModel):
    changed_by: str
    months: int = Field(ge=1, le=60)
    warn_days: int = Field(ge=0, le=365)


class UrgencyIn(BaseModel):
    changed_by: str
    warn_days: int = Field(ge=0, le=30)


class SecondIn(BaseModel):
    changed_by: str
    over_eur: float = Field(ge=0, le=100_000_000)
    new_supplier: bool
    bank_days: int = Field(ge=0, le=365)
    legal_red: bool


class AbcXyzIn(BaseModel):
    changed_by: str
    a_pct: float = Field(gt=0, lt=100)
    b_pct: float = Field(gt=0, le=100)
    x_max: float = Field(gt=0, le=10)
    y_max: float = Field(gt=0, le=10)
    window_months: int = Field(ge=1, le=60)
    min_months: int = Field(ge=2, le=24)


class SummaryIn(BaseModel):
    changed_by: str
    silent_days: int = Field(ge=1, le=60)
    offer_days: int = Field(ge=0, le=30)
    contract_days: int = Field(ge=1, le=365)


class CompanyIn(BaseModel):
    changed_by: str
    name: str = Field(max_length=200)
    address: str = Field(default="", max_length=300)
    pib: str = Field(default="", max_length=20)
    mb: str = Field(default="", max_length=20)
    account: str = Field(default="", max_length=60)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=60)
    vat_payer: bool = False


class MailTestIn(BaseModel):
    changed_by: str
    to: str


class WhoIn(BaseModel):
    changed_by: str


def _effective(session: Session, base: Settings) -> Settings:
    return base.model_copy(update=store.overrides(session, base))


def _view(session: Session, base: Settings) -> dict:
    eff = _effective(session, base)
    saved = store.stored(session, base)
    last = fx.latest(session)
    return {
        "ai": {
            "provider": eff.ai_provider,
            "model": eff.ai_model,
            "key": store.key_state(session, base),
            "providers": list(store.PROVIDERS),
        },
        "fx": {
            "source": eff.fx_source,
            "rsd_per_eur": eff.fx_rsd_per_eur,
            "usd_per_eur": eff.fx_usd_per_eur,
            "manual_rsd_per_eur": saved.get("fx_rsd_per_eur", base.fx_rsd_per_eur),
            "manual_usd_per_eur": saved.get("fx_usd_per_eur", base.fx_usd_per_eur),
            "rate_date": last.rate_date.isoformat() if last else None,
            "fetched_at": last.fetched_at.isoformat() if last else None,
            "url": base.fx_nbs_url,
            "history": [
                {
                    "rate_date": r.rate_date.isoformat(),
                    "rsd_per_eur": r.rsd_per_eur,
                    "usd_per_eur": r.usd_per_eur,
                    "fetched_at": r.fetched_at.isoformat(),
                }
                for r in fx.history(session)
            ],
        },
        "signals": {
            "price_rise_pct": eff.signal_price_rise_pct,
            "lead_rise_pct": eff.signal_lead_rise_pct,
            "lead_rise_days": eff.signal_lead_rise_days,
        },
        "invoices": {"tolerance_pct": eff.invoice_tolerance_pct},
        "summary": {
            "silent_days": eff.summary_silent_days,
            "offer_days": eff.summary_offer_days,
            "contract_days": eff.summary_contract_days,
        },
        "urgency": {"warn_days": eff.urgency_warn_days},
        "abcxyz": {
            "a_pct": eff.abc_a_pct,
            "b_pct": eff.abc_b_pct,
            "x_max": eff.xyz_x_max,
            "y_max": eff.xyz_y_max,
            "window_months": eff.abc_window_months,
            "min_months": eff.xyz_min_months,
        },
        "second": {
            "over_eur": eff.second_over_eur,
            "new_supplier": bool(eff.second_new_supplier),
            "bank_days": eff.second_bank_days,
            "legal_red": bool(eff.second_legal_red),
        },
        "ai_usage": usage.this_month(session, eff),
        "company": {
            "name": eff.company_name,
            "address": eff.company_address,
            "pib": eff.company_pib,
            "mb": eff.company_mb,
            "account": eff.company_account,
            "email": eff.company_email,
            "phone": eff.company_phone,
            "vat_payer": bool(eff.company_vat_payer),
            "pdf_missing": pdf_missing(eff),
        },
        # how mail leaves, for a person to check; the password is only reported as set or not
        "mail": {
            "real": eff.mail_real_send_enabled,
            "host": eff.smtp_host,
            "port": eff.smtp_port,
            "security": eff.smtp_security,
            "from": eff.mail_from,
            "login": bool(eff.smtp_user and eff.smtp_password),
            "allowed": sorted(eff.allowed_recipients),
            "problem": config_problem(eff),
        },
        "rechecks": {"months": eff.recheck_months, "warn_days": eff.recheck_warn_days},
        "scoring": {
            "delivery_history_weight": eff.weight_delivery_history,
            "delivery_history_min_orders": eff.delivery_history_min_orders,
        },
    }


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(422, str(exc))


@router.get("")
def read(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    return _view(session, settings)


@router.put("/ai")
def save_ai(body: AiIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    if body.provider not in store.PROVIDERS:
        raise _bad(ValueError(f"provider must be one of {', '.join(store.PROVIDERS)}"))
    model = body.model.strip()
    if not model:
        raise _bad(ValueError("model name is required"))
    values: dict = {"ai_provider": body.provider, "ai_model": model}
    key = (body.api_key or "").strip()
    if key:
        if not key.startswith(KEY_PREFIX) or len(key) < 30 or any(c.isspace() for c in key):
            raise _bad(
                ValueError(f"that does not look like an Anthropic API key (it starts with {KEY_PREFIX})")
            )
        values["anthropic_api_key"] = key
    try:
        if body.clear_key:
            store.remove(session, body.changed_by, "anthropic_api_key")
        has_key = bool(key) or (not body.clear_key and store.key_state(session, settings)["set"])
        if body.provider == "anthropic" and not has_key:
            raise store.SettingsError("save an API key first, or choose the mock provider")
        store.save(session, settings, body.changed_by, values)
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/ai/limit")
def save_ai_limit(
    body: AiLimitIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """How many documents a month the subscription includes. Work above it goes on and is counted."""
    try:
        store.save(session, settings, body.changed_by, {"ai_monthly_documents": body.monthly_documents})
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.post("/ai/test")
def test_ai(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    """One tiny call with the saved key, to tell the person at once whether it works."""
    eff = _effective(session, settings)
    if not eff.anthropic_api_key:
        return {"ok": False, "detail": "No API key is saved."}
    return check_key(eff.anthropic_api_key, eff.ai_model)


def check_key(api_key: str, model: str) -> dict:
    import anthropic

    try:
        client = anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=20)
        client.messages.create(
            model=model, max_tokens=8, messages=[{"role": "user", "content": "Reply with OK."}]
        )
    except anthropic.AuthenticationError:
        return {"ok": False, "detail": "The key was rejected (401). Check that it is copied in full."}
    except anthropic.PermissionDeniedError:
        return {"ok": False, "detail": "The key has no access to this model or workspace (403)."}
    except anthropic.NotFoundError:
        return {"ok": False, "detail": f"Model “{model}” was not found for this key."}
    except anthropic.RateLimitError:
        return {"ok": False, "detail": "The key works but is rate limited right now (429). Try again later."}
    except anthropic.APIConnectionError:
        return {"ok": False, "detail": "Cannot reach api.anthropic.com from this machine."}
    except anthropic.APIError as exc:
        return {"ok": False, "detail": f"The API answered with an error ({type(exc).__name__})."}
    return {"ok": True, "detail": f"The key works with {model}."}


@router.put("/company")
def save_company(
    body: CompanyIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """The company that letters and quote PDFs come from."""
    values = {k: " ".join(v.split()) for k, v in body.model_dump(exclude={"changed_by", "vat_payer"}).items()}
    if values["pib"] and not valid_pib(values["pib"]):
        raise _bad(ValueError("the PIB is not valid: nine digits, the last one is a check digit"))
    if values["mb"] and not (len(values["mb"]) == 8 and values["mb"].isdigit()):
        raise _bad(ValueError("the registration number (MB) has eight digits"))
    if values["email"] and not address_of(values["email"]):
        raise _bad(ValueError("the company email is not a valid address"))
    saved = {f"company_{k}": v for k, v in values.items()} | {"company_vat_payer": int(body.vat_payer)}
    try:
        store.save(session, settings, body.changed_by, saved)
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.post("/mail/test")
def test_mail(
    body: MailTestIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """One short message to an address the person names, over the same path as every other letter."""
    if not address_of(body.to):
        raise _bad(ValueError("enter one valid email address"))
    eff = _effective(session, settings)
    mail = OutboundMail(
        body.to.strip(),
        "PowerProcurement: test",
        "Ovo je probna poruka iz aplikacije PowerProcurement.\nThis is a test message from PowerProcurement.",
        approved_by=body.changed_by,
    )
    try:
        went = MailSender(eff).send(mail)
    except (SendRefused, SendFailed) as exc:
        return {"ok": False, "detail": str(exc)}
    except OSError as exc:
        return {"ok": False, "detail": f"the mail server cannot be reached ({type(exc).__name__})"}
    session.add(
        AuditLog(
            actor="human",
            actor_id=body.changed_by.strip(),
            action="mail.test",
            payload={"to": body.to, "via": went},
        )
    )
    session.commit()
    return {
        "ok": True,
        "detail": "Sent to Mailpit (demo mode)." if went == "mailpit" else f"Sent to {body.to.strip()}.",
    }


@router.put("/fx")
def save_fx(body: FxIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    if body.source not in store.FX_SOURCES:
        raise _bad(ValueError(f"source must be one of {', '.join(store.FX_SOURCES)}"))
    values: dict = {"fx_source": body.source}
    for key, v in (("fx_rsd_per_eur", body.rsd_per_eur), ("fx_usd_per_eur", body.usd_per_eur)):
        if v is not None:
            if not 0 < v < 100000:
                raise _bad(ValueError("exchange rates must be positive numbers"))
            values[key] = v
    try:
        if body.source == "nbs" and fx.latest(session) is None:
            fx.refresh(session, settings)
        store.save(session, settings, body.changed_by, values)
        store.apply(session, settings)
    except fx.FxError as exc:
        session.rollback()
        raise HTTPException(502, f"Could not fetch National Bank of Serbia rates: {exc}") from exc
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/scoring")
def save_scoring(
    body: ScoringIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """Weight of the delivery-history criterion and how many delivered orders a supplier needs for it."""
    try:
        store.save(
            session,
            settings,
            body.changed_by,
            {
                "weight_delivery_history": body.delivery_history_weight,
                "delivery_history_min_orders": body.delivery_history_min_orders,
            },
        )
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/invoices")
def save_invoices(
    body: InvoicesIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """How far a supplier invoice may differ from its order before it is shown as differing."""
    try:
        store.save(session, settings, body.changed_by, {"invoice_tolerance_pct": body.tolerance_pct})
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/signals")
def save_signals(
    body: SignalsIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """Thresholds for the article signals on a request's offers."""
    try:
        store.save(
            session,
            settings,
            body.changed_by,
            {
                "signal_price_rise_pct": body.price_rise_pct,
                "signal_lead_rise_pct": body.lead_rise_pct,
                "signal_lead_rise_days": body.lead_rise_days,
            },
        )
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/rechecks")
def save_rechecks(
    body: RechecksIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """How long a supplier screening stays current, and how far ahead the re-check list looks."""
    try:
        store.save(
            session,
            settings,
            body.changed_by,
            {"recheck_months": body.months, "recheck_warn_days": body.warn_days},
        )
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/urgency")
def save_urgency(
    body: UrgencyIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """How many days before its reply-by date a request is shown as coming up."""
    try:
        store.save(session, settings, body.changed_by, {"urgency_warn_days": body.warn_days})
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/second")
def save_second(
    body: SecondIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """When a purchase order needs a second person. Each rule is off until it is set."""
    try:
        store.save(
            session,
            settings,
            body.changed_by,
            {
                "second_over_eur": body.over_eur,
                "second_new_supplier": int(body.new_supplier),
                "second_bank_days": body.bank_days,
                "second_legal_red": int(body.legal_red),
            },
        )
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/abcxyz")
def save_abcxyz(
    body: AbcXyzIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """Boundaries of the ABC and XYZ classes and the history they look at."""
    if body.b_pct <= body.a_pct:
        raise HTTPException(422, "the B boundary must be above the A boundary")
    if body.y_max <= body.x_max:
        raise HTTPException(422, "the Y boundary must be above the X boundary")
    try:
        store.save(
            session,
            settings,
            body.changed_by,
            {
                "abc_a_pct": body.a_pct,
                "abc_b_pct": body.b_pct,
                "xyz_x_max": body.x_max,
                "xyz_y_max": body.y_max,
                "abc_window_months": body.window_months,
                "xyz_min_months": body.min_months,
            },
        )
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.put("/summary")
def save_summary(
    body: SummaryIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    """Thresholds for the daily summary."""
    try:
        store.save(
            session,
            settings,
            body.changed_by,
            {
                "summary_silent_days": body.silent_days,
                "summary_offer_days": body.offer_days,
                "summary_contract_days": body.contract_days,
            },
        )
        store.apply(session, settings)
    except store.SettingsError as exc:
        session.rollback()
        raise _bad(exc) from exc
    return _view(session, settings)


@router.post("/fx/refresh")
def refresh_fx(
    body: WhoIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
):
    if not body.changed_by.strip():
        raise _bad(ValueError("a named person is required for this action"))
    try:
        row = fx.refresh(session, settings)
        store.save(session, settings, body.changed_by, {"fx_source": "nbs"})
        store.apply(session, settings)
    except fx.FxError as exc:
        session.rollback()
        raise HTTPException(502, f"Could not fetch National Bank of Serbia rates: {exc}") from exc
    return {**_view(session, settings), "fetched": row.rate_date.isoformat()}
