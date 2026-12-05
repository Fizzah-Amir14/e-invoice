"""Per-layout accuracy of one field across cached extractions, with examples.

Usage:  python -m scripts.check_field seller.vat_id
        python -m scripts.check_field buyer_reference --split test_seen
        python -m scripts.check_field iban --split test_seen --model openai/gpt-oss-20b
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from src.extract import cache_path
from src.metrics import canonical, field_matches, flatten
from src.normalize import normalize


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("field", help="e.g. seller.vat_id, iban, totals.total_with_vat")
    parser.add_argument("--model", default="openai/gpt-oss-120b")
    parser.add_argument("--text", default="pymupdf")
    parser.add_argument("--split", default=None, help="dev, test_seen or test_heldout")
    parser.add_argument("--examples", type=int, default=8)
    args = parser.parse_args()

    data = Path("data") / args.split if args.split else Path("data/synthetic")
    with (data / "manifest.csv").open(encoding="utf-8") as f:
        layouts = {row["id"]: row["layout"] for row in csv.DictReader(f)}

    counts, examples, not_run = Counter(), [], 0
    for invoice_id, layout in layouts.items():
        cache = cache_path(args.model, invoice_id, args.text)
        if not cache.exists():
            not_run += 1
            continue
        truth = flatten(canonical(json.loads((data / "json" / f"{invoice_id}.json").read_text(encoding="utf-8"))))
        raw = json.loads(cache.read_text(encoding="utf-8"))["data"]
        pred = flatten(canonical(normalize(raw) if raw else {}))
        expected, got = truth.get(args.field), pred.get(args.field)

        if field_matches(args.field, expected, got):
            status = "correct"
        elif got is None:
            status = "missing"
        else:
            status = "wrong"
        if status != "correct" and len(examples) < args.examples:
            examples.append((invoice_id, layout, status, expected, got))
        counts[(layout, status)] += 1

    print(f"{args.field}  ({args.model}, {args.text}, {data})")
    if not_run:
        print(f"  ({not_run} invoices without a cached extraction were skipped)")
    print(f"\n{'layout':<11}{'correct':>9}{'missing':>9}{'wrong':>8}")
    for layout in sorted({l for l, _ in counts}):
        c, m, w = (counts[(layout, s)] for s in ("correct", "missing", "wrong"))
        print(f"{layout:<11}{c:>9}{m:>9}{w:>8}")
    if examples:
        print(f"\nNot correct (first {args.examples}):")
        for invoice_id, layout, status, expected, got in examples:
            print(f"  {invoice_id} [{layout}] {status}: expected {expected!r}, got {got!r}")


if __name__ == "__main__":
    main()