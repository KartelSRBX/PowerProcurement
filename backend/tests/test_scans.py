"""Scans and photos of supplier answers: the model reads the picture, the app shows what it read, and a person
still compares and saves. The model is a stand-in here."""

import base64
import io

import pytest
from PIL import Image

from app.ai import livecheck, load_prompt
from app.ai.anthropic_adapter import AnthropicAdapter
from app.ai.base import AIFile
from app.ai.replay import recording_key
from app.assist import files
from app.assist.schemas import ScannedReply
from app.pipeline.service import PipelineError
from tests.test_assist import ai, sent_flow  # noqa: F401
from tests.test_files_orders import make_pdf, upload
from tests.test_pipeline_e2e import client  # noqa: F401

ANSWER = {
    "transcript": "PONUDA\nSTM32F407VGT6 | 12,50 EUR\n100nF | [unreadable]",
    "confidence": 0.9,
    "is_offer": True,
    "lines": [{"item": 1, "unit_price": 12.5, "currency": "EUR", "lead_time_days": 10}],
    "problems": ["the price of item 2 cannot be read"],
}


def photo(size=(300, 200), fmt="JPEG", mode="RGB", exif=None, **kw):
    out = io.BytesIO()
    Image.new(mode, size, **kw).save(out, fmt, **({"exif": exif} if exif else {}))
    return out.getvalue()


def test_a_scan_goes_to_the_model_as_a_document_and_shows_what_was_read(ai):  # noqa: F811
    c, fake = ai
    rid, sids = sent_flow(c, fake)
    fake.answers["supplier_scan"] = ANSWER
    data = make_pdf(None)
    r = upload(c, rid, sids[0], "ponuda.pdf", data).json()
    assert fake.files == (AIFile("application/pdf", data),)
    assert r["text"].startswith("[File: ponuda.pdf]\nPONUDA") and "[unreadable]" in r["text"]
    assert any("compare every number" in w for w in r["warnings"]) and r["read_by"] == "fake-model"
    assert r["proposal"]["covers_all_items"] is False and "cannot be read" in r["problems"][0]
    assert c.get(f"/requests/{rid}/offers").json() == []  # still only a proposal
    assert c.get("/settings").json()["ai_usage"]["documents"] >= 1  # and it counts as a document


def test_a_photo_is_turned_upright_made_smaller_and_loses_the_camera_data(ai):  # noqa: F811
    c, fake = ai
    rid, sids = sent_flow(c, fake)
    fake.answers["supplier_scan"] = ANSWER
    exif = Image.Exif()
    exif[0x0112], exif[0x0110] = 6, "Phone of Somebody"  # taken sideways; the model of the phone
    assert upload(c, rid, sids[0], "IMG_1.JPG", photo((4000, 3000), exif=exif)).status_code == 200
    [sent] = fake.files
    img = Image.open(io.BytesIO(sent.data))
    assert sent.media_type == "image/jpeg" and img.size == (1932, files.IMAGE_EDGE)
    assert not img.getexif() and b"Phone of Somebody" not in sent.data


def test_a_see_through_png_gets_a_white_background():
    data = photo(fmt="PNG", mode="RGBA", color=(0, 0, 0, 0))
    img = Image.open(io.BytesIO(files.scan("a.png", data).data))
    assert min(img.getpixel((5, 5))) > 250


def test_without_the_ai_a_scan_is_refused_with_a_way_out(client, ai):  # noqa: F811
    from app.config import get_settings
    from app.main import app
    from tests.test_pipeline_e2e import SETTINGS

    c, fake = ai
    rid, sids = sent_flow(c, fake)
    app.dependency_overrides[get_settings] = lambda: SETTINGS
    for name, data in (("scan.pdf", make_pdf(None)), ("foto.jpg", photo())):
        r = upload(c, rid, sids[0], name, data)
        assert r.status_code == 409 and "by hand" in r.json()["detail"], name


def test_when_the_model_fails_the_form_opens_empty_with_a_note(ai):  # noqa: F811
    c, fake = ai
    rid, sids = sent_flow(c, fake)
    fake.answers["supplier_scan"] = RuntimeError("down")
    r = upload(c, rid, sids[0], "foto.png", photo(fmt="PNG")).json()
    assert r["proposal"]["total_price"] is None and "failed" in r["ai"]["note"] and r["read_by"] == "manual"


def test_a_pdf_with_text_is_still_read_as_text():
    assert files.scan("offer.pdf", make_pdf("Unit price 12.50 EUR")) is None
    assert files.scan("offer.xlsx", b"x") is None


def test_a_damaged_photo_a_huge_one_and_a_long_scan_are_refused(monkeypatch):
    with pytest.raises(PipelineError, match="could not be opened"):
        files.scan("a.jpg", b"not a picture")
    with pytest.raises(PipelineError, match="could not be opened"):
        files.scan("a.jpg", photo(fmt="GIF"))  # the name says one thing, the file is another
    monkeypatch.setattr(files, "MAX_PIXELS", 1000)
    with pytest.raises(PipelineError, match="too large"):
        files.scan("a.jpg", photo())
    monkeypatch.setattr(files, "MAX_SCAN_PAGES", 0)
    with pytest.raises(PipelineError, match="1 pages"):
        files.scan("a.pdf", make_pdf(None))


def test_the_live_adapter_puts_files_before_the_text():
    from types import SimpleNamespace

    sent = {}

    def parse(**kw):
        sent.update(kw)
        usage = SimpleNamespace(input_tokens=1, output_tokens=1)
        return SimpleNamespace(
            parsed_output=ScannedReply.model_validate(ANSWER), stop_reason="end_turn", usage=usage
        )

    adapter = AnthropicAdapter("k", "m", 10, client=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    variables = {"items": "1. x", "received_date": "2026-12-23", "supplier_name": "S"}
    prompt = load_prompt("supplier_scan", "v1")
    adapter.extract(
        prompt, variables, ScannedReply, (AIFile("application/pdf", b"%PDF"), AIFile("image/jpeg", b"jpg"))
    )
    pdf, jpg, text = sent["messages"][0]["content"]
    assert pdf["type"] == "document" and pdf["source"]["media_type"] == "application/pdf"
    assert jpg["type"] == "image" and base64.b64decode(jpg["source"]["data"]) == b"jpg"
    assert text["type"] == "text" and "scan or a photo" in text["text"]
    assert next(iter(ScannedReply.model_fields)) == "transcript"  # written before the facts
    one, two = (recording_key(prompt, variables, (AIFile("image/jpeg", d),)) for d in (b"a", b"b"))
    assert one != two  # a recorded answer belongs to its picture


def test_the_live_check_draws_an_offer_the_reader_accepts():
    assert files.scan("offer.jpg", livecheck.scanned_offer()).media_type == "image/jpeg"
