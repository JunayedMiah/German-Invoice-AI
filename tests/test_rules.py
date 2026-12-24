from datetime import date
from decimal import Decimal

import pytest

from docai.pdf_text import pdf_to_text
from docai.regex_extractor import extract_with_regex, parse_german_amount
from docai.schema import ExtractionError, Invoice
from docai.validation import check_invoice, iban_is_valid, vat_id_is_valid


def good_invoice(**changes) -> Invoice:
    data = dict(
        invoice_number="RE-1",
        invoice_date=date(2026, 3, 1),
        seller_name="Test GmbH",
        seller_vat_id="DE123456789",
        iban="DE89370400440532013000",
        net_amount=Decimal("100.00"),
        vat_rate=Decimal("19"),
        vat_amount=Decimal("19.00"),
        gross_amount=Decimal("119.00"),
    )
    return Invoice(**{**data, **changes})


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1.234,56", Decimal("1234.56")),
        ("0,99", Decimal("0.99")),
        ("12.000,00", Decimal("12000.00")),
    ],
)
def test_parse_german_amount(text, expected):
    assert parse_german_amount(text) == expected


def test_iban_check():
    assert iban_is_valid("DE89 3704 0044 0532 0130 00")  # a well-known valid example IBAN
    assert not iban_is_valid("DE89 3704 0044 0532 0130 01")  # last digit changed


def test_good_invoice_has_no_issues():
    assert check_invoice(good_invoice(), today=date(2026, 12, 1)) == []


@pytest.mark.parametrize(
    "changes, expected_issue",
    [
        ({"gross_amount": Decimal("120.00")}, "Brutto"),
        (
            {"vat_rate": Decimal("16"), "vat_amount": Decimal("16.00"), "gross_amount": Decimal("116.00")},
            "MwSt-Satz",
        ),
        ({"vat_amount": Decimal("7.00"), "gross_amount": Decimal("107.00")}, "passt nicht"),
        ({"invoice_date": date(2030, 1, 1)}, "Zukunft"),
        ({"iban": "DE00370400440532013000"}, "IBAN"),
        ({"seller_vat_id": "123"}, "USt-IdNr"),
    ],
)
def test_bad_invoices_are_flagged(changes, expected_issue):
    issues = check_invoice(good_invoice(**changes), today=date(2026, 12, 1))
    assert any(expected_issue in issue for issue in issues)


def test_regex_reads_layout_a_and_b(invoices_dir, labels):
    for name in ["rechnung_000_A.pdf", "rechnung_001_B.pdf"]:
        inv = extract_with_regex(pdf_to_text((invoices_dir / name).read_bytes()))
        assert inv.invoice_number == labels[name]["invoice_number"]
        assert str(inv.gross_amount) == labels[name]["gross_amount"]


def test_regex_fails_on_unknown_layout(invoices_dir):
    with pytest.raises(ExtractionError):
        extract_with_regex(pdf_to_text((invoices_dir / "rechnung_002_C.pdf").read_bytes()))


@pytest.mark.parametrize(
    "gross, should_be_flagged",
    [("119.01", False), ("119.02", False), ("119.03", True), ("118.98", False), ("119.05", True)],
)
def test_rounding_accepted_rejected(gross, should_be_flagged):
    invoice = good_invoice(gross_amount=Decimal(gross))
    issues = check_invoice(invoice, today=date(2026, 12, 1))
    flagged = any("Brutto" in issue for issue in issues)
    assert flagged == should_be_flagged


@pytest.mark.parametrize(
    "vat_id, valid",
    [
        ("DE123456789", True),
        ("DE 123 456 789", True),  # spaces are ignored
        ("NL123456789B01", True),
        ("ESB12345678", True),
        ("LU12345678", True),
        ("IE1234567X", True),
        ("DE12345678", False),  # German, but only 8 digits
        ("DE26ZZZ00000006194", False),  # SEPA creditor ID, not a VAT ID
        ("GB123456789", False),  # not in the EU since Brexit
        ("XX123456789", False),
    ],
)
def test_vat_id_formats(vat_id, valid):
    assert vat_id_is_valid(vat_id) == valid


@pytest.mark.parametrize(
    "seller_name, flagged",
    [
        ("Müller Bürobedard GmbH", False),
        ("Müller Bürobedarf GmbH", True),
        ("Müller Bürobedar GmbH", True),
    ],
)
def test_seller_name_must_be_printed_on_invoice(seller_name, flagged):
    text = "Müller Bürobedard\nGmbH\nRechnungsnummer: RE-1"
    issues = check_invoice(good_invoice(seller_name=seller_name), today=date(2026, 12, 1), text=text)
    assert any("Verkäufername" in issue for issue in issues) == flagged
