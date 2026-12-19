from datetime import date
from decimal import Decimal
from pathlib import Path

from docai.db import InvoiceStore
from docai.schema import Invoice

Path("data/try.db").unlink(missing_ok=True)
store = InvoiceStore("sqlite:///data/try.db")

inv = Invoice(
    invoice_number="RE-1", invoice_date= date(2026, 3, 1), seller_name="Test GmbH",
    net_amount=Decimal("100.00"), vat_rate=Decimal("19"),
    vat_amount=Decimal("19.00"), gross_amount=Decimal("119.00"),
)

print("Vorher da?", store.exists("hash-abc"))
new_id = store.save("test.pdf", "hash-abc", inv, issues=[])
print("Neue id:", new_id)
print("Jetzt da?", store.exists("hash-abc"))

store.save("kaputt.pdf", "hash-xyz", inv, issues=["IBAN ist ungueltig"])

for row in store.list_invoices():
    print(row["id"], row["file_name"], row["status"], row["issues"])

print("Nur review:", [r["file_name"] for r in store.list_invoices("needs_review")])

store.save("kopie.pdf", "hash-abc", inv, issues=[])