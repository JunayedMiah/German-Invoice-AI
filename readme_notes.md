# README notes: German Invoice AI

Collected while building the project. Everything here really happened or was measured;
use it to write the final README. Fill in the `[ ]` placeholders after the evaluation (chapter 7).

---
## [![CI](https://github.com/JunayedMiah/German-Invoice-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/JunayedMiah/German-Invoice-AI/actions/workflows/ci.yml)

## Results (to fill in after evaluation on real invoices)

| Method | Field accuracy | Invoices fully correct | Time / invoice | Cost |
| --- | --- | --- | --- | --- |
| Regex baseline | [ ] | [ ] | [ ] | 0 |
| Qwen 2.5 7B (Ollama, local) | [ ] | [ ] | [ ] | 0 |
| OpenAI (optional) | [ ] | [ ] | [ ] | [ ] |

Synthetic sanity check (not for the README headline): regex reads layouts A and B perfectly
(20/20 invoices) and fails on all 10 invoices of layout C, which uses unfamiliar labels
("Belegnummer", "Zwischensumme", "Zu zahlen", "Umsatzsteuer (19%)").
The LLM reads layout C without any new rules.

---

## Engineering decisions (each one has a reason)

- **Money as `Decimal`, never `float`.** `0.1 + 0.2 != 0.3` in binary floats; invoice totals must be exact.
- **Validation like an accountant.** The LLM can misread digits, so every invoice is checked:
  net + VAT = gross (2-cent tolerance for rounding), VAT rate in {0, 7, 19},
  VAT amount = net x rate, date not in the future, IBAN checksum (ISO 13616, mod 97),
  USt-IdNr. format (DE + 9 digits). Problems send the invoice to a review queue instead of rejecting it.
- **What validation cannot catch:** a wrong invoice number, buyer and seller swapped,
  all amounts wrong in the same proportion. That is why a separate evaluation against labels is needed.
- **Duplicate detection by content, not by file name.** SHA-256 of the PDF bytes, checked before the
  (expensive) LLM call, plus a UNIQUE constraint in the database as the last line of defence.
- **LLM retry with feedback.** If the JSON is invalid, the model sees its own answer and the exact
  Pydantic error message, and gets one more try. Plain "try again" tends to repeat the same mistake.
- **`temperature=0` and JSON mode** for repeatable, parseable answers.
- **One source of truth for the prompt schema.** The JSON schema in the prompt is generated from the
  Pydantic model, including field descriptions, so prompt and code cannot drift apart.
- **Local LLM (Ollama) by default, for GDPR.** Invoices contain names, addresses and IBANs; with a local
  model nothing leaves the machine. Switching to OpenAI is a `.env` change, no code change.
- **Dependency injection for testability.** The LLM client, the database and "today" can be passed in,
  so tests run offline, free and deterministic with a fake LLM client (21 tests).
- On real invoices, regex failed on all 9 dev documents, mostly on the amounts
  (VAT amount missing in 8/9, net in 7/9): every shop writes totals differently.

---

## Stories worth telling (real bugs and fixes)

1. **The silently empty review queue.** A typo in a status string (`"need_review"`) made the review queue
   return an empty list, with no error. Fixed by replacing the strings with a `StrEnum` (`Status.OK`,
   `Status.NEEDS_REVIEW`) and one `status_for()` function. A typo now fails loudly, and the API rejects
   an unknown status with HTTP 422 ("Input should be 'ok' or 'needs_review'").

2. **The blocked server (measured).** The upload endpoint was `async` but called the slow, synchronous
   pipeline directly, which blocked the event loop. While one invoice was processed (fake LLM taking 4 s),
   `/health` answered only after **3.5 s**. After moving the pipeline into a thread with
   `run_in_threadpool`, `/health` answered in **0.005 s**.

3. **Safe retries (idempotency), found by accident.** During a slow LLM call I reloaded the browser.
   The server finished the job anyway and saved the invoice, but nobody saw the 201. My retry returned
   **409 in about one second** instead of creating a duplicate, because duplicates are detected by content
   hash. Without that check, the invoice would have been stored (and possibly paid) twice.

4. **The `setdefault` trap.** `state.setdefault("store", InvoiceStore())` looked correct and all tests
   passed, but Python evaluates arguments before the call, so a real database file was created during
   every test run. Fixed with an explicit `if "store" not in state:`. Lesson: passing tests are not proof;
   check side effects too.

5. **Clear errors when the LLM is down.** If Ollama is not running (or times out), the API returns
   **503 Service Unavailable** with "LLM server is not reachable. Is Ollama running?" instead of a
   meaningless 500. Tools like n8n can treat 503 as temporary and retry. A failed attempt leaves no
   half-written data behind.

6. **How the LLM tells seller from buyer.** Both company names appear on the invoice. The LLM uses the
   field description in the schema ("company that issued the invoice"), the German word "An:"
   (= recipient) and the usual letterhead layout. The regex baseline can only guess "first line".

7. **Bad file vs. bad environment.** The batch CLI catches errors per file, so one broken PDF goes to failed/ and the rest     continue. But if the LLM server is down, every file would fail for a reason that is not its fault. So APIConnectionError    is handled separately: stop the batch, leave all files in the inbox, exit with code 1 so schedulers notice. Re-running      after starting Ollama just works. A copy-paste bug moved failed files into processed/ while the screen said "FAILED". Found only by checking where the files actually went. Now covered by a test.

8. **The LLM "corrects" names it should copy.** In a test invoice the seller was spelled
   "Müller Bürobedard GmbH" (a typo of the common word "Bürobedarf"). The LLM returned
   "Bürobedarf" both times: it fixed a word it was supposed to copy exactly. Regex never does
   this, and validation cannot catch it. Only the evaluation against labels found it.
   Real company names are often not dictionary words, so this matters.

9. **Prompt iteration on the dev set (9 real invoices):** fully correct 5/9 -> 6/9, field
  accuracy 93.3% -> 96.7%, no regressions, 0 silent errors before and after. Remaining errors
  (net amount on retail invoices, SEPA creditor ID as VAT ID) are all caught by validation.
  Stopped here to avoid overfitting 9 documents. Cost: +10% tokens.

10. **The worst error: invented amounts.** On one real invoice the amounts were an image, while the
  rest of the PDF was normal text. The LLM never saw a total, but returned 11,899.99 instead of
  629.53. Its invented net, VAT and gross were consistent, so every arithmetic check passed.
  Next steps: require the gross amount to be printed in the text, and use OCR for such pages.

---

## SQLite vs PostgreSQL (things learned the hard way)

- SQLite does **not enforce foreign keys** unless `PRAGMA foreign_keys=ON` is set on every connection.
- SQLite stores `Numeric` internally as floating point; SQLAlchemy converts back to `Decimal` on read.
  PostgreSQL `NUMERIC` is exact.
- SQLite does not store time zones; timestamps are written in UTC by the code.
- Conclusion: SQLite for development and this demo, PostgreSQL for production money data.
  Switching is a `DATABASE_URL` change.

---

## Limitations and next steps

- **Background jobs for slow processing:** return `202 Accepted` with a job id immediately, let clients
  poll `GET /jobs/{id}`. Avoids users reloading during long LLM calls.
- **OCR** for scanned PDFs (currently rejected with a clear 422 message).
- **Line items** in a second table with a foreign key to invoices.
- **Invoices with several VAT rates** (7 % and 19 % on one invoice) are not supported yet.
- **Migrations with Alembic** instead of `create_all`, so the schema can change without deleting data.
- **Prompt evaluation discipline:** keep a held-out set of real invoices that is only used once,
  after the prompt is final (the same mistake as tuning on the test set).

## test:
- Boundary tests for the 2-cent rounding tolerance (119.02 accepted, 119.03 flagged). Changing > to >= breaks them, so the exact limit is protected.

- **Speed:** Qwen 2.5 7B on a laptop CPU needs about 46 s and 1,163 tokens per invoice
  (30 synthetic invoices in about 23 minutes). Fine for an overnight batch, too slow for
  interactive upload. Options: smaller model, shorter prompt (the JSON schema is most of
  the tokens), GPU or a hosted API.

## Results on real invoices (test set, used once, code at tag eval-v1)

15 invoices from 10 companies, not used while writing the prompt.

| | Regex baseline | Qwen 2.5 7B (local) |
| --- | --- | --- |
| Field accuracy | 0% | 92.7% |
| Fully correct invoices | 0 / 15 | 7 / 15 |
| Wrong, sent to review | - | 5 |
| Wrong, saved as "ok" | - | 3 |
| Correct, but sent to review | - | 0 |

- First run: 90.7% and 4/15. Three label errors were then corrected from the PDFs;
  prompt, code and validation stayed unchanged.
- German invoices: 7/10 fully correct. English: 0/5 (only two companies).
- About 58-74 s per invoice on a laptop.
- Conclusion: it reduces manual work, but is not safe to run without human checks yet.