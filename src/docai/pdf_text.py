"""Step-1: turn a PDF into plain text."""
import io

import pdfplumber


class PDFReadError(ValueError):
    """The file is not a readable PDF, or has no text layer (e.g. a scanned image)."""
    
def pdf_to_text(pdf_bytes: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
    except Exception as e: #pdfplumber raises many different errors for broken files
        raise PDFReadError(f"Could not read PDF: {e}") from e
    
    text = "\n".join(pages).strip()
    if not text:
        raise PDFReadError("No text found. Scanned PDFs need OCR first.")
    return text