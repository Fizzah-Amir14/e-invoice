"""Per-layout accuracy of one field across all cached extractions.

Usage:  python -m scripts.check_field seller.vat_id
        python -m scripts.check_field iban --model openai/gpt-oss-20b
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from src.extract import cache_path
from src.metrics import canonical, flatten, norm

DATA = Path("data/synthetic")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("field", help="e.g. seller.vat_id, iban, totals.total_with_vat")
    parser.add_argument("--model", default="openai/gpt-oss-120b")
    parser.add_argument("--text", default="pymupdf")
    args = parser.parse_args()

    with (DATA / "manifest.csv").open(encoding="utf-8") as f:
        layouts = {row["id"]: row["layout"] for row in csv.DictReader(f)}

    counts = Counter()
    examples = []
    for invoice_id, layout in layouts.items():
        cache = cache_path(args.model, invoice_id, args.text)
        if not cache.exists():
            continue
        truth = flatten(canonical(json.loads((DATA / "json" / f"{invoice_id}.json").read_text(encoding="utf-8"))))
        pred = flatten(canonical(json.loads(cache.read_text(encoding="utf-8"))["data"]))
        expected, got = truth.get(args.field), pred.get(args.field)

        if norm(expected) == norm(got):
            status = "correct"
        elif got is None:
            status = "missing"
        else:
            status = "wrong"
            if len(examples) < 5:
                examples.append((invoice_id, layout, expected, got))
        counts[(layout, status)] += 1

    print(f"{args.field}  ({args.model}, {args.text})\n")
    print(f"{'layout':<9}{'correct':>9}{'missing':>9}{'wrong':>8}")
    for layout in sorted({l for l, _ in counts}):
        c, m, w = (counts[(layout, s)] for s in ("correct", "missing", "wrong"))
        print(f"{layout:<9}{c:>9}{m:>9}{w:>8}")
    if examples:
        print("\nWrong values (first 5):")
        for invoice_id, layout, expected, got in examples:
            print(f"  {invoice_id} [{layout}] expected {expected!r}, got {got!r}")


if __name__ == "__main__":
    main()