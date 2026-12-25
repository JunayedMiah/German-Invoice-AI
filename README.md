# German Invoice AI

[![CI](https://github.com/JunayedMiah/German-Invoice-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/JunayedMiah/German-Invoice-AI/actions/workflows/ci.yml)

Reads German PDF invoices with a **local LLM**, checks the result like an accountant would, and
sends doubtful invoices to a human instead of trusting the model.

Typing invoice data by hand is slow. Hand-written rules break as soon as a company uses a different
layout. LLMs handle new layouts, but they make mistakes and sound sure about them. This project
combines the three: the LLM reads, fixed rules check, and a person decides the unclear cases.

## Results on real invoices

Measured on 15 real invoices from 10 companies that were not used while writing the prompt.

| | Regex baseline | Qwen 2.5 7B (local) |
| --- | --- | --- |
| Field accuracy | 0 % | **92.7 %** |
| Invoices with every field correct | 0 / 15 | **7 / 15** |
| Wrong, sent to human review | – | 5 |
| **Wrong, but saved as "ok"** | – | **3** |
| Correct, but sent to review | – | 0 |
| Time per invoice (laptop) | < 0.01 s | about 1 minute |

**What this means:** the system reduces manual work, but it is not ready to run without human checks.
When it asks for a review, there really was a mistake (5 of 5). But 3 of the 10 invoices marked "ok"
still contained an error.

The regex baseline reads two of my three synthetic layouts perfectly and none of the real invoices.

## What went wrong, and why

| Cause | Invoices | Caught? |
| --- | --- | --- |
| Gross amount used as net (prices include VAT) | 3 | yes |
| Hyphen in the invoice number lost during PDF text extraction | 2 | yes |
| Amounts were an image, so the LLM **invented** them | 1 | **no** |
| Wrong text used as the seller name | 1 | **no** |
| Legal name returned without the brand name | 1 | **no** |

The invented amounts are the most important finding. The LLM never saw a total, but returned net, VAT
and gross values that added up perfectly, so every arithmetic check passed. **Numbers that are
consistent are not necessarily true.** Three of the eight problems also started before the LLM, in the
PDF text extraction.

## How it works

```mermaid
flowchart LR
    A[PDF] --> B{Same file<br/>seen before?}
    B -- yes --> C[Rejected as duplicate]
    B -- no --> D[Extract text]
    D --> E[LLM returns JSON]
    E --> F[Check the rules]
    F -- no problems --> G[(ok)]
    F -- problems --> H[(needs_review)]
```

Every invoice is checked for:

- net + VAT = gross, and VAT amount = net × rate (2 cents tolerance for rounding)
- a VAT rate that exists in Germany (0, 7 or 19 %)
- a valid IBAN checksum and a plausible EU VAT ID (strict for German ones)
- an invoice date that is not in the future
- a seller name and invoice number that are really printed on the invoice

The last check exists because the LLM "corrected" an unusual company name into a common German word,
even when the prompt told it not to.

## Quick start

You need Python 3.12 and [Ollama](https://ollama.com).

```bash
git clone https://github.com/JunayedMiah/German-Invoice-AI.git
cd German-Invoice-AI
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt -e .

ollama pull qwen2.5:7b
python scripts/make_invoices.py  # 30 synthetic invoices in data/synthetic
```

**API** (interactive docs at http://localhost:8000/docs):

```bash
uvicorn docai.api:app
```

Upload a PDF to `POST /invoices`. Example response for a synthetic invoice:

```json
{
  "id": 1,
  "status": "ok",
  "issues": [],
  "invoice": {
    "invoice_number": "RE-2026-1002",
    "invoice_date": "2026-08-03",
    "seller_name": "Bäckerei Hofman",
    "seller_vat_id": "DE226478448",
    "iban": "DE70866267389914853944",
    "net_amount": "20.97",
    "vat_rate": "19",
    "vat_amount": "3.98",
    "gross_amount": "24.95",
    "currency": "EUR"
  }
}
```

`GET /invoices?status=needs_review` returns the review queue.

**A whole folder at once:** put PDFs into `data/inbox`, then run

```bash
python -m docai.cli data/inbox
```

Finished files move to `processed/`, unreadable ones to `failed/`. If the LLM server is down, the
batch stops and the remaining files stay in the inbox.

**With Docker** (Ollama must be running on your computer):

```bash
docker compose up --build
```

**Invoices by e-mail (n8n):**

```bash
docker compose --profile n8n up -d
```

Open http://localhost:5678, import `n8n/invoice-from-email.json` and add your own IMAP and Telegram
credentials. n8n then reads new e-mails, sends the PDF to the API and notifies you on Telegram if an
invoice needs review or could not be processed. The message contains only the invoice ID and the
reason, no names or amounts.
**Tests** (no LLM needed, a few seconds):

```bash
pytest
```

## Design decisions

- **Local model by default.** Invoices contain names, addresses and bank details. With Ollama they
  never leave the computer.
- **Duplicates are found by file content, not by name.** The check runs before the slow LLM call, so
  sending the same file twice is safe.
- **Retry with feedback.** If the LLM returns invalid JSON, it sees the exact error and gets one more try.
- **Money is stored as `Decimal`**, because `0.1 + 0.2` is not exactly `0.3` with floats.
- **Clear error codes:** 409 duplicate, 415 not a PDF, 422 unreadable, 503 LLM not reachable.
- **Tests use a fake LLM**, so they are fast, free and always give the same result. They run on every push.

## How I evaluated it

1. I labelled real invoices by hand, before running any model on them.
2. I split them by company into 9 development and 15 test invoices, so the test contains only new
   companies. At most 3 invoices per company were used.
3. I improved the prompt on the development set only (5/9 to 6/9 fully correct), then froze prompt,
   code and rules as tag [`eval-v1`](https://github.com/JunayedMiah/German-Invoice-AI/tree/eval-v1).
4. I ran the test set. The first result was 90.7 % field accuracy and 4/15 fully correct, with 6
   unnoticed errors. Checking against the PDFs showed that 3 of my own labels were wrong. I corrected
   those labels and measured again with the same code, which gave the table above.

The invoices are private and not part of this repository. To try the evaluation on synthetic data:

```bash
python scripts/evaluate.py data/synthetic --extractor regex
python scripts/evaluate.py data/synthetic --extractor llm
```

## Limitations

- **Small test set.** With 15 invoices, one invoice changes the result by almost 7 percentage points.
- **No OCR.** Fully scanned PDFs are rejected. PDFs where only a part is an image are not detected yet.
- **One VAT rate per invoice**, and only invoices in euros.
- **English invoices:** 0 of 5 were fully correct, but they came from only two companies.
- **E-invoices:** Germany is introducing structured e-invoices for domestic B2B sales in 2027 and 2028.
  This project is for what stays PDF, such as invoices to consumers and from small or foreign companies.

## Next steps

- Send an invoice to review if its total is not printed in the extracted text, then measure again on
  new invoices
- OCR for scanned pages and images
- Read embedded ZUGFeRD data directly and use the LLM only when there is none

## Tech stack

Python 3.12, FastAPI, Pydantic, SQLAlchemy (SQLite), pdfplumber, Ollama with Qwen 2.5 7B, pytest, Ruff,
GitHub Actions