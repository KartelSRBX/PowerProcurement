"""Checks every AI step against the live model, on invented data. Nothing is sent and nothing is stored.

Run:  python -m app.ai.livecheck            # every step once
      python -m app.ai.livecheck --gold     # also the 16 gold emails (the parsing accuracy figure)
      python -m app.ai.livecheck --only quote_draft

It uses the key from Settings (or ANTHROPIC_API_KEY) and the configured model, and it costs money: each
line is one paid call. A step passes only when the answer has the facts that were put into the text; the
letters go through the same checks as in the app."""

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.ai import load_prompt
from app.ai.base import AIAdapter, AIFile, AIResult
from app.ai.tasks import set_adapter_factory
from app.assist import drafts
from app.assist.schemas import (
    CustomerAnswer,
    Narrative,
    ScannedReply,
    ScoreExplanation,
    SupplierPool,
    SupplierReply,
)
from app.config import Settings
from app.intake.schemas import ParsedRequest
from app.legal.schemas import ContractReview
from app.models import AuditLog
from app.rfq.templates import ItemLine

ITEMS = [ItemLine("Raspberry Pi 5 8GB", 25, "SC1112"), ItemLine("napajanje 27W USB-C", 25, None)]
REF = "PP-00077"
CONTRACT = (
    "1. Isporuka. Prodavac isporučuje robu u roku od 10 dana od porudžbine.\n"
    "2. Ekskluzivnost. Kupac se obavezuje da pet godina kupuje ovu vrstu robe isključivo od Prodavca.\n"
    "3. Plaćanje. Kupac plaća u roku od 15 dana od prijema fakture."
)


@dataclass
class Outcome:
    step: str
    ok: bool
    detail: str
    confidence: float | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0


class Watch:
    """Passes calls through and remembers the last answer, for the figures in the report."""

    def __init__(self, inner: AIAdapter):
        self.inner = inner
        self.last: AIResult | None = None

    def extract(self, prompt, variables, schema, *files):
        self.last = None
        self.last = self.inner.extract(prompt, variables, schema, *files)
        return self.last


class NoDatabase:
    """Stands in for the session. Keeps the log entries, so we can say why a draft was not used."""

    def __init__(self):
        self.logs: list = []

    def add(self, row) -> None:
        self.logs.append(row)

    def commit(self) -> None:
        pass


def _wrong(**checks: bool) -> str:
    return ", ".join(name.replace("_", " ") for name, fine in checks.items() if not fine)


def _intake(p: ParsedRequest) -> str:
    return _wrong(
        is_request=p.is_request,
        language=p.language == "sr",
        two_items=len(p.items) == 2,
        quantities=sorted(i.quantity or 0 for i in p.items) == [10, 40],
        budget=(p.budget_amount, p.budget_currency) == (1250000, "RSD"),
        deadline=p.needed_by is not None and p.needed_by.isoformat() == "2027-02-15",
        country=p.delivery_country == "RS",
    )


def _reply(p: SupplierReply) -> str:
    prices = {ln.item: (ln.unit_price, ln.currency) for ln in p.lines}
    return _wrong(
        is_offer=p.is_offer,
        prices=prices == {1: (78.5, "EUR"), 2: (9.9, "EUR")},
        lead_time=14 in {p.lead_time_days, *(ln.lead_time_days for ln in p.lines)},
        warranty_reported_missing=any("warrant" in m.lower() or "garan" in m.lower() for m in p.missing),
    )


def _pool(p: SupplierPool) -> str:
    return _wrong(
        suggests_the_distributor=[s.supplier_id for s in p.suggestions] == [12],
        explains_the_shortlisted=[e.supplier_id for e in p.explanations] == [3],
    )


def _contract(p: ContractReview) -> str:
    return _wrong(
        finds_exclusivity=any("isključivo" in f.quote for f in p.findings),
        quotes_word_for_word=all(f.quote.strip() in CONTRACT for f in p.findings),
    )


# (step, prompt variables, answer schema, check: "" when fine, otherwise what is wrong)
READING: list[tuple[str, dict[str, str], type[BaseModel], Callable]] = [
    (
        "intake",
        {
            "received_date": "2026-12-23",
            "sender": "nabavka@kupac.example",
            "subject": "Упит за понуду",
            "body": "Поштовани,\n\nмолим вас понуду за:\n- 10 ком лаптоп Lenovo ThinkPad E14\n"
            "- 40 ком SSD Samsung 990 PRO 1TB\n\nБуџет нам је 1.250.000 динара, испорука у Нови Сад до "
            "15. фебруара 2027.\n\nПоздрав,\nКупац д.о.о.",
        },
        ParsedRequest,
        _intake,
    ),
    (
        "supplier_reply",
        {
            "items": "1. [25] Raspberry Pi 5 8GB (part number SC1112)\n2. [25] napajanje 27W USB-C",
            "received_date": "2026-12-23",
            "supplier_name": "Dobavljač d.o.o.",
            "text": "Poštovani,\n\nSC1112: 78,50 EUR/kom, na stanju.\nNapajanje 27W: 9,90 EUR/kom.\n"
            "Rok isporuke za celu porudžbinu je 2 nedelje, plaćanje avansno, minimalna količina 10 kom, "
            "ponuda važi do 15.01.2027.\n\nPozdrav",
        },
        SupplierReply,
        _reply,
    ),
    (
        "customer_answer",
        {
            "currency": "EUR",
            "price": "2,890.00",
            "quote": "Ukupna cena: 2.890,00 EUR (bez PDV-a)",
            "text": "Hvala na ponudi. Imamo jeftiniju, ako možete 2.700,00 EUR odmah poručujemo.",
        },
        CustomerAnswer,
        lambda p: _wrong(
            counter_offer=p.kind == "counter", price=p.price == 2700, currency=p.currency == "EUR"
        ),
    ),
    (
        "supplier_pool",
        {
            "items": "1. 25 x Raspberry Pi 5 8GB (part number SC1112)",
            "shortlisted": "3 | Mikro Ploče | country RS; categories electronics; brands Raspberry Pi; "
            "product types single-board computers; 4 past deals",
            "candidates": "12 | Farnell | country GB; categories electronics; brands Raspberry Pi, Texas "
            "Instruments; product types development boards, components; 9 past deals\n"
            "15 | Toner Centar | country RS; categories electronics; brands HP, Canon; product types toner "
            "cartridges, printer paper; 2 past deals",
        },
        SupplierPool,
        _pool,
    ),
    (
        "score_explain",
        {
            "ranked": json.dumps(
                [
                    {"offer_id": 1, "supplier": "Alfa", "country": "RS", "excluded": False, "total": 82.0,
                     "scores": {"price": 70, "lead_time": 100}, "flags": [], "landed_cost_eur": 2210.0,
                     "lead_time_days": 7},
                    {"offer_id": 2, "supplier": "Beta", "country": "DE", "excluded": False, "total": 74.5,
                     "scores": {"price": 100, "lead_time": 35}, "flags": [], "landed_cost_eur": 1980.0,
                     "lead_time_days": 20},
                ]
            ),
            "weights": json.dumps({"price": 50, "lead_time": 50}),
        },
        ScoreExplanation,
        lambda p: _wrong(
            both_offers={s.offer_id for s in p.suppliers} == {1, 2}, names_the_first="Alfa" in p.summary
        ),
    ),
    (
        "narrative",
        {
            "topic": "incoming email and the funnel over the last 30 days",
            "data": json.dumps({"emails": 41, "requests": 18, "quotes_sent": 12, "won": 5, "lost": 3}),
        },
        Narrative,
        lambda p: _wrong(
            has_points=3 <= len(p.points) <= 5, cites_a_figure=any(c.isdigit() for c in " ".join(p.points))
        ),
    ),
    (
        "contract_review",
        {
            "role": "buy",
            "role_text": "we buy from the other party",
            "checked": "- Payment term\n- Delivery term",
            "text": CONTRACT,
        },
        ContractReview,
        _contract,
    ),
]  # fmt: skip


def _variables(step: str) -> dict[str, str]:
    return next(v for name, v, _, _ in READING if name == step)


def _letters(s: Settings, db) -> dict[str, Callable[[], tuple]]:
    needs = ["cenu po komadu", "rok isporuke"]
    sup = "Dobavljač d.o.o."
    return {
        "rfq_draft": lambda: drafts.rfq_text(db, s, "sr", sup, ITEMS, "2027-02-15", REF),
        "quote_draft": lambda: drafts.quote_text(db, s, "sr", ITEMS, 2890, "EUR", 14, REF),
        "invoice_draft": lambda: drafts.invoice_text(db, s, "en", "Supplier Ltd", ITEMS, "2,210.00 EUR", REF),
        "followup_draft": lambda: drafts.followup_text(db, s, "sr", sup, ITEMS, needs, REF),
        "reminder_draft": lambda: drafts.reminder_text(db, s, "sr", ITEMS, 2890, "EUR", REF),
        "order_confirmation_draft": lambda: drafts.order_confirmation_text(
            db, s, "sr", ITEMS, 2890, "EUR", 14, REF
        ),
        "delivery_question_draft": lambda: drafts.delivery_question_text(db, s, "sr", sup, ITEMS, REF),
        "delay_question_draft": lambda: drafts.delay_question_text(
            db, s, "sr", sup, ITEMS, REF, "2027-02-15"
        ),
    }


SCAN = "supplier_scan"
SCAN_LINES = (
    "PONUDA br. 114/2026",
    "Raspberry Pi 5 8GB (SC1112)    25 kom    78,50 EUR/kom",
    "Napajanje 27W USB-C            25 kom     9,90 EUR/kom",
    "Rok isporuke: 2 nedelje. Avans 30%. Ponuda važi do 31.01.2027.",
)


def scanned_offer() -> bytes:
    """An invented offer as a slightly crooked grey photo, so that there is no text layer to lean on."""
    import io

    from PIL import Image, ImageDraw, ImageFont

    from app.pdf_layout import FONTS

    page = Image.new("L", (1600, 900), 235)
    draw, font = ImageDraw.Draw(page), ImageFont.truetype(str(FONTS / "DejaVuSans.ttf"), 38)
    for n, line in enumerate(SCAN_LINES):
        draw.text((100, 140 + n * 120), line, fill=45, font=font)
    out = io.BytesIO()
    page.rotate(1.5, fillcolor=235).save(out, "JPEG", quality=70)
    return out.getvalue()


def _scan(p: ScannedReply) -> str:
    return _reply(p) or _wrong(transcript="114/2026" in p.transcript and "78,50" in p.transcript)


def steps() -> list[str]:
    return [r[0] for r in READING] + [SCAN] + list(_letters(None, None))


def run_checks(adapter: AIAdapter, settings: Settings, only: str | None = None, say=lambda o: None):
    watch, out = Watch(adapter), []

    def note(step: str, started: float, problem: str) -> None:
        r = watch.last
        if r is not None and not problem and r.parsed.confidence < settings.ai_confidence_threshold:
            problem = "right answer, but the confidence is below the limit, so the app would not use it"
        o = Outcome(
            step,
            not problem,
            problem or "ok",
            r.parsed.confidence if r else None,
            r.input_tokens if r else 0,
            r.output_tokens if r else 0,
            round(time.monotonic() - started, 1),
        )
        out.append(o)
        say(o)

    for step, variables, schema, check in READING:
        if only in (None, step):
            t = time.monotonic()
            try:
                problem = check(watch.extract(load_prompt(step, "v1"), variables, schema).parsed)
                problem = problem and f"wrong: {problem}"
            except Exception as exc:  # noqa: BLE001 - one failed step must not hide the others
                problem = f"{type(exc).__name__}: {str(exc)[:200]}"
            note(step, t, problem)
    if only in (None, SCAN):
        t = time.monotonic()
        try:
            variables = {k: v for k, v in _variables("supplier_reply").items() if k != "text"}
            files = (AIFile("image/jpeg", scanned_offer()),)
            problem = _scan(watch.extract(load_prompt(SCAN, "v1"), variables, ScannedReply, files).parsed)
            problem = problem and f"wrong: {problem}"
        except Exception as exc:  # noqa: BLE001 - as above
            problem = f"{type(exc).__name__}: {str(exc)[:200]}"
        note(SCAN, t, problem)
    set_adapter_factory(lambda _settings: watch)
    try:
        for step in _letters(settings, None):
            if only in (None, step):
                t, db = time.monotonic(), NoDatabase()
                watch.last = None
                _subject, _body, by = _letters(settings, db)[step]()
                logged = next((str(x.payload.get("error")) for x in db.logs if isinstance(x, AuditLog)), by)
                note(step, t, "" if by.startswith("AI ") else logged)
    finally:
        set_adapter_factory(None)
    return out


def main() -> int:
    from app.ai.factory import make_adapter
    from app.config import get_settings
    from app.db import get_session
    from app.runtime import store

    parser = argparse.ArgumentParser(description="Check every AI step against the live model (paid calls).")
    parser.add_argument("--only", choices=steps(), help="one step instead of all")
    parser.add_argument("--gold", action="store_true", help="also measure parsing on the 16 gold emails")
    args = parser.parse_args()
    try:
        store.apply(next(get_session()))  # the key and model entered in the Settings tab
    except Exception as exc:  # noqa: BLE001 - without a database the environment is enough
        print(f"Settings from the database were not read ({type(exc).__name__}); using the environment.")
    settings = get_settings()
    if not settings.anthropic_api_key:
        print("No API key: enter it in Settings, or set ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2
    settings = settings.model_copy(update={"ai_provider": "anthropic"})
    print(f"Model: {settings.ai_model}")

    def say(o: Outcome) -> None:
        conf = f"{o.confidence:.2f}" if o.confidence is not None else "-"
        print(
            f"{'PASS' if o.ok else 'FAIL'}  {o.step:26} {conf:>5} {o.seconds:6.1f}s  {o.detail}", flush=True
        )

    adapter = make_adapter(settings)
    results = run_checks(adapter, settings, args.only, say)
    tokens = (sum(o.tokens_in for o in results), sum(o.tokens_out for o in results))
    print(
        f"{sum(o.ok for o in results)} of {len(results)} steps passed; tokens in {tokens[0]}, out {tokens[1]}"
    )
    failed = any(not o.ok for o in results)
    if args.gold:
        from app.intake.evaluate import run_eval

        report = run_eval(adapter)
        print(json.dumps(report.summary(settings.ai_confidence_threshold), indent=2, ensure_ascii=False))
        for err in report.errors:
            print("ERROR", err, file=sys.stderr)
        failed = failed or bool(report.errors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
