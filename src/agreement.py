"""Two-model agreement as a confidence signal.

An invoice is auto-approved only if the primary model's XML is accepted by KoSIT
AND an independent checker model extracts the same value for every scored field.
Everything else goes to human review. No tunable parameters: the rule is fixed.

Usage:  python -m src.agreement --split test_seen
Requires: python -m src.evaluate --split <split> --model <primary> (for the KoSIT results).
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from src.extract import cache_path, version_tag
from src.metrics import NOT_SCORED, canonical, field_matches, flatten
from src.normalize import normalize

RESULTS = Path("eval/results")


def load_pred(model: str, invoice_id: str, text: str):
    cache = cache_path(model, invoice_id, text)
    if not cache.exists():
        return None
    raw = json.loads(cache.read_text(encoding="utf-8"))["data"]
    return normalize(raw) if raw else {}


def disagreements(a: dict, b: dict) -> list[str]:
    """Scored fields where two extractions differ (no ground truth involved)."""
    fa, fb = flatten(canonical(a)), flatten(canonical(b))
    keys = {k for k in fa.keys() | fb.keys() if k.rsplit(".", 1)[-1] not in NOT_SCORED}
    return sorted(k for k in keys if not field_matches(k, fa.get(k), fb.get(k)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True, choices=["dev", "test_seen", "test_heldout"])
    parser.add_argument("--primary", default="openai/gpt-oss-120b")
    parser.add_argument("--checker", default="openai/gpt-oss-20b")
    parser.add_argument("--text", default="pymupdf")
    args = parser.parse_args()

    tag = version_tag(args.text)
    per_invoice = RESULTS / args.split / tag / args.primary.replace("/", "_") / "per_invoice.csv"
    with per_invoice.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["status"] != "not_run"]

    alone, combined = Counter(), Counter()
    disagree_fields = Counter()
    missing_checker = 0

    for r in rows:
        accepted = r["kosit"] == "accepted"
        correct = r["fully_automated"] == "True"
        silent = r["silent_error"] == "True"

        if accepted:                                   # primary model alone
            alone["auto"] += 1
            alone["correct"] += correct
            alone["silent"] += silent

        checker = load_pred(args.checker, r["id"], args.text)
        if checker is None:
            missing_checker += 1
            agree = False                              # no second opinion -> review
        else:
            diffs = disagreements(load_pred(args.primary, r["id"], args.text) or {}, checker)
            agree = not diffs
            for d in diffs:
                disagree_fields[d.split(".")[0] if ".*" not in d else d] += 1

        if accepted and agree:                         # primary + checker
            combined["auto"] += 1
            combined["correct"] += correct
            combined["silent"] += silent
        elif silent:
            combined["silent_caught"] += 1
        elif correct:
            combined["correct_to_review"] += 1

    n = len(rows)
    pct = lambda k, total: f"{k}/{total} ({k / total:.0%})" if total else "0"
    print(f"{args.split}: primary {args.primary}, checker {args.checker}, {n} invoices")
    if missing_checker:
        print(f"  ({missing_checker} invoices have no checker extraction yet -> counted as review)")
    print("\n                       auto-approved     of those correct   silent errors")
    print(f"  primary alone        {pct(alone['auto'], n):<17} {alone['correct']:<18} {alone['silent']}")
    print(f"  with agreement       {pct(combined['auto'], n):<17} {combined['correct']:<18} {combined['silent']}")
    print(f"\n  silent errors caught:            {combined['silent_caught']} of {alone['silent']}")
    print(f"  correct invoices sent to review: {combined['correct_to_review']}")
    if combined["auto"]:
        print(f"  silent-error rate among auto-approved: "
              f"{alone['silent'] / max(alone['auto'], 1):.0%} -> {combined['silent'] / combined['auto']:.0%}")
    print("\n  most frequent disagreements:", ", ".join(f"{k} ({v})" for k, v in disagree_fields.most_common(8)))


if __name__ == "__main__":
    main()