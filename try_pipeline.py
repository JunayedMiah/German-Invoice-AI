from pathlib import Path

from docai.db import InvoiceStore
from docai.llm_extractor import LLMExtractor
from docai.pipeline import DuplicateInvoiceError, process_pdf

Path("data/try_pipeline.db").unlink(missing_ok=True)
store = InvoiceStore("sqlite:///data/try_pipeline.db")
extractor = LLMExtractor()

pdf = Path("data/synthetic/rechnung_002_C.pdf")
print("extractor ist: ", extractor)

result = process_pdf(pdf.name, pdf.read_bytes(), extractor, store)
print(result.invoice)

try:
    process_pdf("anderer_name.pdf", pdf.read_bytes(), extractor, store)
except DuplicateInvoiceError as e:
    print("Duplikat erkant:", e)