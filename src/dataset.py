"""Load (PDF text, ground truth) pairs for extraction and evaluation.

Usage:  python -m src.dataset
"""
from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

from src.schema import Invoice

DATA_DIR = Path("data/synthetic")
TEXT_METHODS = ("pdfplumber", "pymupdf")


@dataclass(frozen=True)
class Example:
    id: str
    layout: str
    text: str                        # what the model sees
    truth: Invoice                   # what the model should return
    text_method: str = "pdfplumber"  # how the text was extracted


def extract_text(pdf_path: Path, method: str = "pdfplumber") -> str:
    """Text of a digital PDF, pages separated by a blank line.

    pdfplumber: reads line by line across the page (keeps table rows together,
                but can interleave side-by-side columns).
    pymupdf:    reads block by block in stored order (keeps columns together,
                but splits table rows into one cell per line).
    """
    if method == "pdfplumber":
        with pdfplumber.open(pdf_path) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
    elif method == "pymupdf":
        import pymupdf
        with pymupdf.open(pdf_path) as doc:
            pages = [page.get_text() for page in doc]
    else:
        raise ValueError(f"unknown text method: {method}")
    return "\n\n".join(pages)


def load_examples(data_dir: Path = DATA_DIR, method: str = "pdfplumber") -> list[Example]:
    with (data_dir / "manifest.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    examples = []
    for row in rows:
        json_path = data_dir / "json" / f"{row['id']}.json"
        pdf_path = data_dir / "pdf" / f"{row['id']}.pdf"
        truth = Invoice.model_validate_json(json_path.read_text(encoding="utf-8"))
        examples.append(Example(row["id"], row["layout"], extract_text(pdf_path, method),
                                truth, method))
    return examples


def main() -> None:
    examples = load_examples()
    layouts = Counter(e.layout for e in examples)
    avg_chars = sum(len(e.text) for e in examples) / len(examples)
    empty = [e.id for e in examples if not e.text.strip()]
    multipage = sum(1 for e in examples if "\n\n" in e.text)

    print(f"Loaded {len(examples)} examples")
    print(f"Layouts: {dict(layouts)}")
    print(f"Average text length: {avg_chars:.0f} characters")
    print(f"Multi-page PDFs: {multipage}")
    print(f"Empty text: {empty or 'none'}")
    print("\n--- Example text (first 600 characters) ---")
    print(examples[0].text[:600])


if __name__ == "__main__":
    main()