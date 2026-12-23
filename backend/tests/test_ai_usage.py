"""The month's count of documents the AI read: what counts, what does not, and that the limit never blocks."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.ai import usage
from app.ai.base import AIResult, Confident
from app.config import Settings
from app.db import Base
from app.models import AiUsage
from tests.test_assist import ai  # noqa: F401
from tests.test_pipeline_e2e import client  # noqa: F401


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _answer(prompt: str) -> AIResult:
    return AIResult(Confident(confidence=0.9), "fake", prompt, "v1", 100, 20)


def test_the_day_page_warns_only_near_the_limit(db):
    from app.pipeline.summary import _ai_documents

    s = Settings(_env_file=None, ai_monthly_documents=1)
    assert _ai_documents(db, s)["count"] == 0
    for text in ("1 of 1 documents used this month", "1 document(s) over the 1 included this month"):
        usage.record(db, _answer("intake"))
        db.commit()
        assert [i["text"] for i in _ai_documents(db, s)["items"]] == [text]


def _read(session, settings, now=None):
    return usage.this_month(session, settings, now)


def test_reading_counts_as_a_document_and_writing_does_not(db):
    s = Settings(_env_file=None)
    for prompt in (
        "intake",
        "supplier_reply",
        "customer_answer",
        "contract_review",
        "quote_draft",
        "narrative",
    ):
        usage.record(db, _answer(prompt))
    db.commit()
    u = _read(db, s)
    assert (u["documents"], u["other"], u["limit"]) == (4, 2, 200)
    assert (u["input_tokens"], u["output_tokens"], u["state"]) == (600, 120, "ok")


def test_last_month_is_not_counted(db):
    s = Settings(_env_file=None)
    now = datetime(2027, 1, 10, tzinfo=UTC)
    old = AiUsage(prompt="intake", model="m", is_document=True, input_tokens=1, output_tokens=1)
    old.created_at = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)
    new = AiUsage(prompt="intake", model="m", is_document=True, input_tokens=1, output_tokens=1)
    new.created_at = now - timedelta(days=9)
    db.add_all([old, new])
    db.commit()
    assert _read(db, s, now)["documents"] == 1


def test_near_and_over_the_limit(db):
    s = Settings(_env_file=None, ai_monthly_documents=5)
    states = []
    for _ in range(6):
        usage.record(db, _answer("intake"))
        db.commit()
        states.append(_read(db, s)["state"])
    assert states == ["ok", "ok", "ok", "near", "near", "over"]
    assert _read(db, s)["over"] == 1


def test_a_real_call_is_counted_(ai):  # noqa: F811
    c, fake = ai
    fake.answers["contract_review"] = {"confidence": 0.9, "findings": []}
    text = "1. Payment. The buyer pays 100% in advance. 2. Governing law. The laws of Germany apply. " * 3
    body = {"by": "Ana", "title": "Supply", "role": "buy", "text": text, "ai_allowed": True}
    contract = c.post("/legal/contracts", json=body).json()
    assert c.get("/settings").json()["ai_usage"]["documents"] == 0  # the rules read it, not the AI
    r = c.post(f"/legal/contracts/{contract['id']}/ai-review", json={"by": "Ana"})
    assert r.status_code == 200, r.text
    assert c.get("/settings").json()["ai_usage"]["documents"] == 1


def test_the_limit_can_be_changed_and_not_below_zero(client):  # noqa: F811
    r = client.put("/settings/ai/limit", json={"changed_by": "Ana", "monthly_documents": 500})
    assert r.status_code == 200 and r.json()["ai_usage"]["limit"] == 500
    r = client.put("/settings/ai/limit", json={"changed_by": "Ana", "monthly_documents": -1})
    assert r.status_code == 422
