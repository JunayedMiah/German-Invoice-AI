"""Measure how well an extractor works. It evaluated on every field by field, against labels.json

usage:
    python scripts/evaluate.py data/eval --extractor llm
    python scripts/evaluate.py data/eval --extractor regex
"""

import argparse
import json
import time
from decimal import Decimal
from pathlib import Path

from docai.llm_extractor import LLMExtractor
from docai.pdf_text import pdf_to_text
from docai.regex_extractor import extract_with_regex
from docai.schema import FIELDS
from docai.validation import check_invoice


def normalise(value) -> str | None:
    """Make '1234.5', Decimal('1234.50') and 1234.5 compare as equal"""
    if value is None or value == "":
        return None
    try:
        return str(Decimal(str(value)).normalize())
    except ArithmeticError:
        return str(value).replace(" ", "").upper()


def run(folder: Path, extractor_name: str) -> dict:
    labels = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
    llm = LLMExtractor() if extractor_name == "llm" else None
    correct = {f: 0 for f in FIELDS}
    perfect_docs = failed_docs = prompt_tokens = completion_tokens = 0
    seconds = 0.0
    caught = silent = false_alarm = 0

    for file_name, truth in labels.items():
        text = pdf_to_text((folder / file_name).read_bytes())
        start = time.perf_counter()
        failed = False
        try:
            if llm:
                result = llm.extract(text)
                invoice = result.invoice
                prompt_tokens += result.prompt_tokens
                completion_tokens += result.completion_tokens
            else:
                invoice = extract_with_regex(text)
            predicted = invoice.model_dump(mode="json")
        except Exception as e:  # a failed document counts as all fields wrong
            print(f"   {file_name}: failed ({type(e).__name__}: {e})")
            predicted = {}
            failed = True
            failed_docs += 1
        seconds += time.perf_counter() - start
        if failed:
            wrong = list(FIELDS)
        else:
            wrong = [f for f in FIELDS if normalise(predicted.get(f)) != normalise(truth.get(f))]
        for f in FIELDS:
            correct[f] += f not in wrong
        perfect_docs += not wrong
        if not failed:
            flagged = bool(check_invoice(invoice, text=text))
            if wrong and flagged:
                caught += 1
            elif wrong:
                silent += 1
                print(f"   {file_name}: Silent Error, wrong but would be saved as ok")
            elif flagged:
                false_alarm += 1
        if wrong and predicted:
            print(f" {file_name}: wrong {wrong}")
            for f in wrong:
                print(f"      {f}: expected {truth.get(f)!r}, got {predicted.get(f)!r}")

    n = len(labels)
    return {
        "extractor": extractor_name,
        "documents": n,
        "field_accuracy": {f: round(correct[f] / n, 3) for f in FIELDS},
        "overall_field_accuracy": round(sum(correct.values()) / (n * len(FIELDS)), 3),
        "documents_fully_correct": round(perfect_docs / n, 3),
        "documents_failed": failed_docs,
        "wrong_and_flagged": caught,
        "wrong_but_ok": silent,
        "correct_but_flagged": false_alarm,
        "avg_seconds_per_document": round(seconds / n, 2),
        "avg_tokens_per_document": round((prompt_tokens + completion_tokens) / n) if llm else 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--extractor", choices=["llm", "regex"], default="llm")
    args = parser.parse_args()

    report = run(args.folder, args.extractor)
    print(json.dumps(report, indent=2))
    out = args.folder / f"report_{args.extractor}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
