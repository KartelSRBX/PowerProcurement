"""The live check itself, run against a fake model: a good answer passes, a wrong one is named."""

import pytest

from app.ai import livecheck
from app.ai.base import AIResult
from app.config import Settings

GOOD = {
    "intake": {
        "is_request": True,
        "language": "sr",
        "category": "it_hardware",
        "items": [{"description": "laptop", "quantity": 10}, {"description": "SSD", "quantity": 40}],
        "budget_amount": 1250000,
        "budget_currency": "RSD",
        "needed_by": "2027-02-15",
        "delivery_country": "RS",
    },
    "supplier_scan": {
        "transcript": "PONUDA br. 114/2026\nRaspberry Pi 5 8GB | 25 kom | 78,50 EUR/kom",
        "is_offer": True,
        "lines": [
            {"item": 1, "unit_price": 78.5, "currency": "EUR"},
            {"item": 2, "unit_price": 9.9, "currency": "EUR"},
        ],
        "lead_time_days": 14,
        "missing": ["warranty"],
    },
    "customer_answer": {"kind": "counter", "price": 2700, "currency": "EUR"},
    "quote_draft": {
        "subject": "Ponuda [PP-00077]",
        "body": "25 x Raspberry Pi 5 8GB\n25 x napajanje 27W USB-C\nUkupno 2.890,00 EUR, rok 14 dana.",
    },
}


class Fake:
    def __init__(self, answers, confidence=0.95):
        self.answers, self.confidence = answers, confidence

    def extract(self, prompt, variables, schema, files=()):
        return AIResult(
            schema.model_validate(self.answers[prompt.id] | {"confidence": self.confidence}),
            "fake",
            prompt.id,
            prompt.version,
            7,
            3,
        )


@pytest.fixture
def settings():
    return Settings(_env_file=None, ai_provider="anthropic", anthropic_api_key="test")


def one(answers, settings, step, **kw):
    [outcome] = livecheck.run_checks(Fake(answers, **kw), settings, only=step)
    return outcome


@pytest.mark.parametrize("step", GOOD)
def test_good_answers_pass(settings, step):
    o = one(GOOD, settings, step)
    assert o.ok and (o.tokens_in, o.tokens_out) == (7, 3)


def test_a_wrong_fact_is_named(settings):
    bad = GOOD | {"customer_answer": {"kind": "counter", "price": 2890, "currency": "EUR"}}
    o = one(bad, settings, "customer_answer")
    assert not o.ok and o.detail == "wrong: price"


def test_a_letter_with_another_price_says_why_it_was_rejected(settings):
    body = GOOD["quote_draft"]["body"] + " Popust: 100 EUR."
    o = one({"quote_draft": {"subject": "Ponuda", "body": body}}, settings, "quote_draft")
    assert not o.ok and "amount that was not given" in o.detail


def test_low_confidence_fails(settings):
    assert "confidence" in one(GOOD, settings, "customer_answer", confidence=0.4).detail


def test_every_prompt_is_covered():
    from app.ai.prompts import PROMPTS_DIR

    prompts = {p.name for p in PROMPTS_DIR.iterdir() if p.is_dir() and p.name not in ("echo", "__pycache__")}
    assert set(livecheck.steps()) == prompts


def test_one_failed_call_does_not_stop_the_rest(settings):
    results = livecheck.run_checks(Fake(GOOD), settings)
    assert len(results) == len(livecheck.steps())
    assert {o.step for o in results if o.ok} == set(GOOD)
