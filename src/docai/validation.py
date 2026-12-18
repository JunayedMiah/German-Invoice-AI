"""Step 3: business rules. An LLM can make mistakes, so we check its answer like an accountant would."""
import re
from datetime import date
from decimal import Decimal

from .schema import Invoice

TOLERANCE = Decimal("0.02")  # allow 2 cents of rounding difference
GERMAN_VAT_RATES = {Decimal("0"), Decimal("7"), Decimal("19")}

def iban_is_valid(iban: str) -> bool:
    """Official IBAN check (ISO 13616): move the first 4 characters to the end,
    turn letters into numbers (A=10 ... Z=35), and the result mod 97 must be 1."""
    iban = iban.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
        return False
    rearranged = iban[4:] + iban[:4]
    as_number = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(as_number) % 97 ==1

def check_invoice(inv: Invoice, today: date | None = None) -> list[str]:
    """Return a list of problems. An empty list means the invoice looks fine."""
    today = today or date.today()
    issues = []
    
    if abs(inv.net_amount + inv.vat_amount - inv.gross_amount) > TOLERANCE:
        issues.append("Netto + MwSt ist nicht gleich Brutto")
        
    if inv.vat_rate not in GERMAN_VAT_RATES:
        issues.append(f"Ungewöhnlicher MwSt-Satz: {inv.vat_rate} %")
    
    expected_vat = (inv.net_amount * inv.vat_rate / 100).quantize(Decimal("0.01"))
    if abs(expected_vat - inv.vat_amount) > TOLERANCE:
        issues.append(f"MwSt-Betrag passt nicht zum Satz (erwartet {expected_vat})")
    
    if inv.invoice_date > today:
        issues.append("Rechnungsdatum liegt in der Zukunft")
    
    if inv.iban and not iban_is_valid(inv.iban):
        issues.append("IBAN ist ungültig (Prüfsumme falsch)")
    
    if inv.seller_vat_id and not re.fullmatch(r"DE\d{9}", inv.seller_vat_id):
        issues.append("USt-IdNr. hat kein gültiges Format")
    
    return issues