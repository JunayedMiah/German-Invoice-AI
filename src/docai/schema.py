"""The shape of one invoice means what we want to extract from every PDF"""
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class Invoice(BaseModel):
    inovoice_number : str = Field(description="Rechnungsnummer")
    invoice_date : date = Field(description="Rechnungsdatum")
    seller_name: str = Field(description="Name of the company that issued the invoice")
    seller_vat_id : str | None = Field(default=None, description="USt-IdNr., e.g. DE123456789")
    iban : str | None = Field(default=None, description="Seller's IBAN for payment")
    net_amount : Decimal = Field(description="Nettobetrag")
    vat_rate : Decimal = Field(description="MwSt-Satz in percent, e.g. 19")
    vat_amount : Decimal = Field(description="MwSt-Betrag")
    gross_amount : Decimal= Field(description="Bruttobetrag / Gesambetrag")
    curryncy: str = "EUR"

FIELDS = list(Invoice.model_fields)
class ExtractionError(Exception): 
    """The extractor could not produce a valid Invoice."""