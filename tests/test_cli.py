import shutil
import sys

import httpx
import pytest
from conftest import FakeLLMClient
from openai import APIConnectionError

from docai import cli
from docai.db import InvoiceStore
from docai.llm_extractor import LLMExtractor

NAME = "rechnung_002_C.pdf"


class DownLLMClient(FakeLLMClient):
    """Behave like an LLM server that is switched off."""
    
    def _create(self, **kwargs):
        raise APIConnectionError(request=httpx.Request("POST", "http://localhost:11434"))


@pytest.fixture
def inbox(tmp_path, invoices_dir):
    folder = tmp_path / "inbox"
    folder.mkdir()
    shutil.copy(invoices_dir / NAME, folder / NAME)
    (folder / "kaputt.pdf").write_bytes(b"not really a pdf")
    return folder


def run_cli(monkeypatch, inbox, tmp_path, llm_client):
    """Run cli.main() as if typed in the terminal, but with a test database and a fake LLM"""
    monkeypatch.setattr(sys, "argv", ["cli", str(inbox)])
    monkeypatch.setattr(cli, "InvoiceStore", lambda: InvoiceStore(f"sqlite:///{tmp_path / 'test.db'}"))
    monkeypatch.setattr(cli, "LLMExtractor", lambda: LLMExtractor(client=llm_client, model="fake"))
    cli.main()


def test_good_file_to_processed_bad_file_to_failed(monkeypatch, inbox, tmp_path, fake_client_for):
    run_cli(monkeypatch, inbox, tmp_path, fake_client_for(NAME))
    assert (inbox / "processed" / NAME).exists()
    assert (inbox / "failed" / "kaputt.pdf").exists()
    assert list(inbox.glob("*.pdf")) == []   # inbox is empty afterwards


def test_llm_down_keeps_files_in_inbox(monkeypatch, inbox, tmp_path):
    with pytest.raises(SystemExit) as stop:
        run_cli(monkeypatch, inbox, tmp_path, DownLLMClient([]))
    assert stop.value.code == 1
    assert (inbox / NAME).exists()      # not moved to failed/: the file is fine, the server is not
    assert not (inbox / "failed" / NAME).exists()