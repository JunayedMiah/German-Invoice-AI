"""step 2: let an LLM read teh invoice text and return structured JSON."""

import json
import time
from dataclasses import dataclass

from openai import OpenAI
from pydantic import ValidationError

from . import config
from .schema import ExtractionError, Invoice

SYSTEM_PROMPT = """Du bist ein System zur Datenextraktion aus deutschen Rechnungen.
Antworte ausschließlich mit einem JSON-Objekt, das diesem JSON-Schema entspricht:
{schema}

Regeln:
- Beträge als Zahl mit Punkt als Dezimaltrennzeichen, z.B. 1234.56 (nicht "1.234,56 EUR").
- Datum im Format YYYY-MM-DD.
- vat_rate in Prozent, z.B. 19.
- IBAN und USt-IdNr. ohne Leerzeichen.
- net_amount, vat_amount und gross_amount sind die Endsummen der ganzen Rechnung,
  inklusive Versandkosten und abzüglich Rabatte. gross_amount ist der zu zahlende Betrag.
- Preise mit "inkl. MwSt." sind Bruttopreise. Steht kein Nettobetrag auf der Rechnung,
  dann net_amount = gross_amount - vat_amount.
- seller_vat_id ist nur die USt-IdNr. (Umsatzsteuer-Identifikationsnummer). Nicht die
  Gläubiger-Identifikationsnummer, Steuernummer, WEEE-Nummer oder Handelsregisternummer.
- Namen und Nummern genau so übernehmen, wie sie in der Rechnung stehen. Nichts korrigieren.
- Wenn ein Feld nicht in der Rechnung steht: null. Erfinde nichts."""


@dataclass
class ExtractionResult:
    invoice: Invoice
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    attempts: int


class LLMExtractor:
    def __init__(self, client=None, model: str | None = None, max_attempts: int = 2):
        # The client can be passed in, so tests can use a fake one instead of a real LLM
        self.client = client or OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)
        self.model = model or config.LLM_MODEL
        self.max_attempts = max_attempts
        schema = json.dumps(Invoice.model_json_schema(), ensure_ascii=False)
        self.system_prompt = SYSTEM_PROMPT.format(schema=schema)

    def extract(self, text: str) -> ExtractionResult:
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": f"Rechnungstext:\n\n{text}"},
        ]
        start = time.perf_counter()
        prompt_tokens = completion_tokens = 0

        for attempt in range(1, self.max_attempts + 1):
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0,
            )
            if response.usage:
                prompt_tokens += response.usage.prompt_tokens
                completion_tokens += response.usage.completion_tokens
            answer = response.choices[0].message.content

            try:
                invoice = Invoice.model_validate(json.loads(answer))
                return ExtractionResult(
                    invoice, round(time.perf_counter() - start, 2), prompt_tokens, completion_tokens, attempt
                )
            except (json.JSONDecodeError, ValidationError) as error:
                # showw the model its mistake and ask once more
                messages.append({"role": "assistant", "content": answer})
                messages.append(
                    {
                        "role": "user",
                        "content": f"Dein JSON war ungültig: {error}. Antworte nur mit korrigiertem JSON.",
                    }
                )
        raise ExtractionError(f"No valid JSON after {self.max_attempts} attempts")
