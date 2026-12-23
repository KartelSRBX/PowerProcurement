"""What the AI was used for this month, against the number of documents the subscription includes.

A document is one text the AI read: a customer's email, a supplier's answer, a customer's answer or a
contract. Letters it drafts and explanations it writes are counted too, but not as documents. Going over the
limit never stops the work: the app shows how many documents are over it, and they are settled separately.
The month is the calendar month in UTC."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import AIResult
from app.config import Settings
from app.models import AiUsage

DOCUMENT_PROMPTS = frozenset(
    {"intake", "supplier_reply", "supplier_scan", "customer_answer", "contract_review"}
)
WARN_SHARE = 0.8  # of the monthly limit


def record(session: Session, result: AIResult) -> None:
    """Adds one row; the caller commits it together with what the answer was used for."""
    session.add(
        AiUsage(
            prompt=result.prompt_id,
            model=result.model,
            is_document=result.prompt_id in DOCUMENT_PROMPTS,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
    )


def month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def this_month(session: Session, settings: Settings, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    rows = session.execute(
        select(
            AiUsage.is_document,
            func.count(),
            func.coalesce(func.sum(AiUsage.input_tokens), 0),
            func.coalesce(func.sum(AiUsage.output_tokens), 0),
        )
        .where(AiUsage.created_at >= month_start(now))
        .group_by(AiUsage.is_document)
    ).all()
    count = {bool(r[0]): r[1] for r in rows}
    used, limit = count.get(True, 0), settings.ai_monthly_documents
    state = "over" if used > limit else "near" if used >= WARN_SHARE * limit else "ok"
    return {
        "month": f"{now:%Y-%m}",
        "documents": used,
        "limit": limit,
        "over": max(0, used - limit),
        "state": state,
        "other": count.get(False, 0),
        "input_tokens": int(sum(r[2] for r in rows)),
        "output_tokens": int(sum(r[3] for r in rows)),
    }
