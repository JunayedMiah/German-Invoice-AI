import json

import pytest
from conftest import FakeLLMClient
from fastapi.testclient import TestClient

from docai import api
from docai.db import InvoiceStore
from docai.llm_extractor import LLMExtractor
from docai.schema import ExtractionError

NAME = "rechnung_002_C.pdf"  # the layout our regex cannot read


def test_llm_extracts_invoice(fake_client_for, labels):
    client = fake_client_for(NAME)
    result = LLMExtractor(client=client, model="fake").extract("Rechnungstext ...")
    assert result.invoice.invoice_number == labels[NAME]["invoice_number"]
    assert result.attempts == 1
    assert client.calls[0]["response_format"] == {"type": "json_object"}
    assert client.calls[0]["temperature"] == 0


def test_llm_retries_after_bad_json(fake_client_for):
    client = fake_client_for(NAME, extra_answers=["das ist kein JSON"])
    result = LLMExtractor(client=client, model="fake").extract("...")
    assert result.attempts == 2
    assert result.prompt_tokens == 200
    assert "ungültig" in client.calls[1]["messages"][-1]["content"]  # the model was told its mistake


def test_llm_gives_up_after_max_attempts():
    client = FakeLLMClient(["kaputt", '{"invoice_number": "nur das"}'])
    with pytest.raises(ExtractionError):
        LLMExtractor(client=client, model="fake").extract("...")


@pytest.fixture
def client(tmp_path, fake_client_for):
    api.state["store"] = InvoiceStore(f"sqlite:///{tmp_path / 'test.db'}")
    api.state["extractor"] = LLMExtractor(client=fake_client_for(NAME), model="fake")
    with TestClient(api.app) as c:
        yield c


def test_upload_saves_invoice(client, invoices_dir, labels):
    pdf = (invoices_dir / NAME).read_bytes()
    r = client.post("/invoices", files={"file": (NAME, pdf, "application/pdf")})
    assert r.status_code == 201
    assert r.json()["status"] == "ok"
    assert r.json()["invoice"]["gross_amount"] == labels[NAME]["gross_amount"]

    saved = client.get("/invoices").json()
    assert len(saved) == 1 and saved[0]["file_name"] == NAME


def test_same_file_twice_is_rejected(client, invoices_dir):
    pdf = (invoices_dir / NAME).read_bytes()
    client.post("/invoices", files={"file": (NAME, pdf, "application/pdf")})
    r = client.post("/invoices", files={"file": ("renamed.pdf", pdf, "application/pdf")})
    assert r.status_code == 409


def test_wrong_total_goes_to_review_queue(tmp_path, labels, invoices_dir):
    wrong = {**labels[NAME], "gross_amount": "999.99"}  # the LLM reads the total wrongly
    api.state["store"] = InvoiceStore(f"sqlite:///{tmp_path / 'test.db'}")
    api.state["extractor"] = LLMExtractor(client=FakeLLMClient([json.dumps(wrong)]), model="fake")
    with TestClient(api.app) as c:
        pdf = (invoices_dir / NAME).read_bytes()
        r = c.post("/invoices", files={"file": (NAME, pdf, "application/pdf")})
        assert r.json()["status"] == "needs_review"
        assert len(c.get("/invoices", params={"status": "needs_review"}).json()) == 1


def test_non_pdf_is_rejected(client):
    r = client.post("/invoices", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_broken_pdf_gives_clear_error(client):
    r = client.post("/invoices", files={"file": ("kaputt.pdf", b"not really a pdf ", "applicaiton/pdf")})
    assert r.status_code == 422
    assert "Could not read PDF" in r.json()["detail"]


def test_unknown_status_is_rejected(client):
    r = client.get("/invoices", params={"status": "need_review"})
    assert r.status_code == 422
