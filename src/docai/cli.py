"""Process every PDF in a folder from the command line.

Usage:
    python -m docai.cli data/inbox
"""

import argparse
import shutil
import sys
from pathlib import Path

from openai import APIConnectionError

from .db import InvoiceStore
from .llm_extractor import LLMExtractor
from .pipeline import DuplicateInvoiceError, process_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="Process all invoices in a folder")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()

    store, extractor = InvoiceStore(), LLMExtractor()
    done_dir, failed_dir = args.folder / "processed", args.folder / "failed"
    done_dir.mkdir(exist_ok=True)
    failed_dir.mkdir(exist_ok=True)

    pdfs = sorted(args.folder.glob("*.pdf"))
    if not pdfs:
        print(f"No pdf files in {args.folder}")
        return

    for pdf in pdfs:
        try:
            result = process_pdf(pdf.name, pdf.read_bytes(), extractor, store)
            print(f"{pdf.name}: {result.status} {result.issues or ''}")
            shutil.move(pdf, done_dir / pdf.name)
        except DuplicateInvoiceError:
            print(f"{pdf.name}: already processed, skipped")
            shutil.move(pdf, done_dir / pdf.name)
        except APIConnectionError:
            print("Bad Connection try again!")
            sys.exit(1)
        except Exception as e:  # one bad file must not stop the whole batch
            print(f"{pdf.name}: FAILED ({e})")
            shutil.move(pdf, failed_dir / pdf.name)


if __name__ == "__main__":
    main()
