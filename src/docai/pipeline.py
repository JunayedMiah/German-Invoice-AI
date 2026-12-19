"""Connects all steps: PDF -> text -> extraction -> validation -> database."""
import hashlib
from dataclasses import dataclass

from .db import InvoiceStore
from .llm_extractor import LLMExtractor
from .pdf_text import pdf_to_text
from .validation import check_invoice


class DuplicateInvoiceError(Exception):
    pass


@dataclass
class ProcessResult:
    id: int
    status: str
    issues: list[str]
    invoice: dict


def process_pdf(
    file_name: str, pdf_bytes: bytes, extractor: LLMExtractor, store: InvoiceStore
) -> ProcessResult:
    # Fingerprint of the file content: same bytes -> same hash, even if renamed
    # check Duplicate
    file_hash = hashlib.sha256(pdf_bytes).hexdigest()
    if store.exists(file_hash):
        raise DuplicateInvoiceError(f"{file_name} was already processed")
    
    # extract details from PDF
    text = pdf_to_text(pdf_bytes)
    
    # Extract invoice by LLM
    result = extractor.extract(text)
    
    # Examine Invoice whether it has issue or not
    issues = check_invoice(result.invoice)
    
    # store data on Database
    new_id = store.save(file_name, file_hash, result.invoice, issues)
    
    return ProcessResult(
        id =new_id,
        status="ok" if not issues else "needs_review",
        issues=issues,
        invoice=result.invoice.model_dump(mode="json")
    )