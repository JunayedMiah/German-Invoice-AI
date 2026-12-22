"""Generate fake German invoices(PDF) with the correct answers (labels.json).

All comapnies are invented. Used for tests and for trying the pipeline without real invoices.
Three different layouts, so we can see where hand-written rules break.

Usage:
    python scripts/make_invoices.py --n 30 --out data/synthetic
"""

import argparse
import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SELLERS = [
    "Müller Bürobedard GmbH",
    "Schneider IT-Service UG",
    "Bäckerei Hofman",
    "Elektro Weber KG",
    "Fischer Druck & Medien GmbH",
    "Grünwald Gartenbau",
    "Nordlicht Software GmbH",
    "Krause Reiningungsdienste",
]

BUYERS = [
    "Becker Logistik GmbH",
    "Praxis Dr. Wagner",
    "Zimmermann Architekten",
    "Cafe Sonnenschein",
    "Hartmann Immobilien KG",
]

ITEMS = [
    ("Druckerpapier A4, 500 Blatt", 4.99),
    ("Wartung Server", 95.00),
    ("Toner schwarz", 64.90),
    ("Beratung (Stunde)", 85.00),
    ("Brötchen-Lieferung", 1.20),
    ("Gartenpflege (Stunde)", 38.50),
    ("Software-Lizenz (Monat)", 29.00),
    ("Büroreinigung", 120.00),
]

CENT = Decimal("0.01")


def money(x: Decimal) -> str:
    """Decimal('1234.5') -> '1.234,50'"""
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def make_iban(rng: random.Random) -> str:
    bban = f"{rng.randint(10000000, 99999999)}{rng.randint(0, 9999999999):010d}"
    numeric = "".join(str(int(c, 36)) for c in bban + "DE00")
    check = 98 - int(numeric) % 97
    return f"DE{check:02d}{bban}"


def spaced(iban: str) -> str:
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


def make_invoice(rng: random.Random, i: int) -> dict:
    vat_rate = rng.choice([Decimal("19"), Decimal("19"), Decimal("7")])
    lines = []
    for name, price in rng.sample(ITEMS, rng.randint(1, 4)):
        qty = rng.randint(1, 12)
        lines.append((name, qty, Decimal(str(price)), (Decimal(str(price)) * qty).quantize(CENT)))
    net = sum(line[3] for line in lines)
    vat = (net * vat_rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)
    gross = net + vat
    return {
        "invoice_number": f"RE-2026-{1000 + i}",
        "invoice_date": date(2026, 1, 1) + timedelta(days=rng.randint(0, 300)),
        "seller_name": rng.choice(SELLERS),
        "buyer": rng.choice(BUYERS),
        "seller_vat_id": f"DE{rng.randint(100000000, 999999999)}",
        "iban": make_iban(rng),
        "lines": lines,
        "net_amount": net,
        "vat_rate": vat_rate,
        "vat_amount": vat,
        "gross_amount": gross,
    }


def draw(inv: dict, path: Path, layout: str) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800

    def line(text, x=50, size=10, gap=16):
        nonlocal y
        c.setFont("Helvetica", size)
        c.drawString(x, y, text)
        y -= gap

    line(inv["seller_name"], size=14, gap=20)
    line("Musterstraße 12, 91052 Erlangen")
    y -= 10
    line(f"An: {inv['buyer']}")
    y -= 10
    d = inv["invoice_date"].strftime("%d.%m.%Y")

    if layout == "A":
        line("RECHNUNG", size=16, gap=24)
        line(f"Rechnungsnummer: {inv['invoice_number']}")
        line(f"Rechnungsdatum: {d}")
    elif layout == "B":
        line(f"Rechnung Nr. {inv['invoice_number']}", size=14, gap=22)
        line(f"Datum: {d}")
    else:  # layout C uses wwords  our regex rules do not knoww
        line("Beleg", size=16, gap=24)
        line(f"Belegnummer {inv['invoice_number']} ausgestellt am {d}")

    y -= 10
    line("Pos. Bezeichnung                Menge            Einzelpreis       Gesamt")
    for n, (name, qty, price, total) in enumerate(inv["lines"], 1):
        line(f"{n}       {name:<32}      {qty:>3}        {money(price):>10} €      {money(total):>9} €")

    y -= 10

    rate = f"{inv['vat_rate']:.0f}"
    if layout == "A":
        line(f"Nettobetrag: {money(inv['net_amount'])} €")
        line(f"MwSt. {rate} %: {money(inv['vat_amount'])} €")
        line(f"Gesamtbetrag: {money(inv['gross_amount'])} €", size=12)
    elif layout == "B":
        line(f"Summe netto {money(inv['net_amount'])} €")
        line(f"zzgl. USt. {rate} % {money(inv['vat_amount'])} €")
        line(f"Rechnungsbetrag: {money(inv['gross_amount'])} €", size=12)
    else:
        line(f"Zwischensumme  .................. {money(inv['net_amount'])} EUR")
        line(f"Umsatzsteuer ({rate}%) .......... {money(inv['vat_amount'])} EUR")
        line(f"Zu zahlen ....................... {money(inv['gross_amount'])} EUR", size=12)

    y -= 20
    line("Zahlbar innerhalb von 14 Tagen ohne Abzug.")
    line(f"Bankverbindung: Sparkasse Erlangen, IBAN:{spaced(inv['iban'])}")
    line(f"USt-IdNr.: {inv['seller_vat_id']}")
    c.save()


def generate(n: int, out: Path, seed: int = 7) -> None:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    labels = {}
    for i in range(n):
        inv = make_invoice(rng, i)
        layout = "ABC"[i % 3]
        name = f"rechnung_{i:03d}_{layout}.pdf"
        draw(inv, out / name, layout)
        labels[name] = {
            "invoice_number": inv["invoice_number"],
            "invoice_date": inv["invoice_date"].isoformat(),
            "seller_name": inv["seller_name"],
            "seller_vat_id": inv["seller_vat_id"],
            "iban": inv["iban"],
            "net_amount": str(inv["net_amount"]),
            "vat_rate": str(inv["vat_rate"]),
            "vat_amount": str(inv["vat_amount"]),
            "gross_amount": str(inv["gross_amount"]),
            "currency": "EUR",
        }
    (out / "labels.json").write_text(json.dumps(labels, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {n} invoices and labels.json to {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=30)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    generate(args.n, args.out, args.seed)


if __name__ == "__main__":
    main()
