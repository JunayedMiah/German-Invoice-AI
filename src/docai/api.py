"""Step 5: a small API, so other tools (n8n, a website) can send invoices."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from openai import APIConnectionError

from .db import InvoiceStore, Status
from .llm_extractor import LLMExtractor
from .pdf_text import PDFReadError
from .pipeline import DuplicateInvoiceError, process_pdf
from .schema import ExtractionError

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Tests put fakes into 'state' before startup; only create real ones if missing.
    # (Not state.setdefault("store", InvoiceStore()) : that would build InvoiceStore every time.)
    if "store" not in state:
        state["store"] = InvoiceStore()
    if "extractor" not in state:
        state["extractor"] = LLMExtractor()
    yield
    state.clear()


app = FastAPI(title="German Invoice AI", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/invoices", status_code=201)
async def upload_invoice(file: UploadFile) -> dict:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(415, "Only PDF files are accepted")
    pdf_bytes = await file.read()
    try:
        # process_pdf wwaits seconds for the LLM; a thread keeps the server free for other requests
        result = await run_in_threadpool(
            process_pdf, file.filename, pdf_bytes, state["extractor"], state["store"]
        )
    except DuplicateInvoiceError as e:
        raise HTTPException(409, str(e)) from e
    except (PDFReadError, ExtractionError) as e:
        raise HTTPException(422, str(e)) from e
    except APIConnectionError as e:
        raise HTTPException(503, "LLM Server is not reachable. Is Ollama running?") from e

    return result.__dict__


@app.get("/invoices")
def list_invoices(status: Status | None = None) -> list[dict]:
    """status = needs_review shows the manual review queuee."""
    return state["store"].list_invoices(status)
