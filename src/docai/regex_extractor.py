"""Baseline: extract fields with hand-written rules (regular expressions).

We compare the LLM against this. If rules were good enough, we wouldn't need an LLM.
"""
import re
from datetime import datetime
from decimal import Decimal

from .schema import ExtractionError, Invoice

AMOUNT = r"(-?[\d.]+,\d{2})"       # German format: 1.234,56

PATTERNS = {
    "invoice_number": r"(?:Rechnungsnummer|Rechnungsnr\.?|Rechnung Nr\.?)\s*:?\s*([A-Z0-9][\w\-/]*)",
    "invoice_date": r"(?:Rechnungsdatum|Datum)\s*:?\s*(\d{2}\.\d{2}\.\d{4})",
    "seller_vat_id": r"USt-?IdNr\.?\s*:?\s*(DE\s?\d{9})",
    "iban": r"IBAN\s*:?\s*(DE\d{2}(?:\s?\d{4}){4}\s?\d{2})",
    "net_amount": r"(?:Nettobetrag|Summe netto|Netto)\s*:?\s*" + AMOUNT,
    "vat_rate": r"(?:MwSt\.?|USt\.?|Umsatzsteuer)\s*(\d{1,2})\s*%",
    "vat_amount": r"(?:MwSt\.?|USt\.?|Umsatzsteuer)\s*\d{1,2}\s*%\s*:?\s*" + AMOUNT,
    "gross_amount": r"(?:Gesamtbetrag|Bruttobetrag|Summe brutto|Rechnungsbetrag)\s*:?\s*" + AMOUNT,
}

def parse_german_amount(text: str) -> Decimal:
    """1.234,56 -> Decimal('1234.56')"""
    return Decimal(text.replace(".","").replace(",","."))

def _find(field: str, text: str) -> str | None:
    match = re.search(PATTERNS[field], text, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None

def extract_with_regex(text: str) -> Invoice:
    found = {field: _find(field, text) for field in PATTERNS}
    required = ["invoice_number", "invoice_date", "net_amount", "vat_rate", "vat_amount", "gross_amount"]
    missing = [f for f in required if found[f] is None]
    if missing:
        raise ExtractionError(f"Regex found no value for: {', '.join(missing)}")
    
    # The seller is usually the first non-empty line of the invoice
    first_line = next(line.strip() for line in text.splitlines() if line.strip())
    
    return Invoice(
        invoice_number=found["invoice_number"],
        invoice_date=datetime.strptime(found["invoice_date"], "%d.%m.%Y").date(),
        seller_name=first_line,
        seller_vat_id=found["seller_vat_id"].replace(" ","") if found["seller_vat_id"] else None,
        iban=found["iban"].replace(" ", "") if found["iban"] else None,
        net_amount=parse_german_amount(found["net_amount"]),
        vat_rate=Decimal(found["vat_rate"]),
        vat_amount=parse_german_amount(found["vat_amount"]),
        gross_amount=parse_german_amount(found["gross_amount"]),
    )