"""Two-model agreement as a confidence signal.

An invoice is auto-approved only if the primary model's XML is accepted by KoSIT
AND an independent checker model extracts the same value for every scored field.
Everything else goes to human review. No tunable parameters: the rule is fixed.

v2: compares only fields that exist in the schema. v1 also compared fields the
models invent outside the schema (e.g. buyer.contact.*), which never reach the
XML and are not scored, so it sent invoices to review for no reason.

Usage:  python -m src.agreement --split test_seen
Requires: python -m src.evaluate --split <split> --model <primary> (for the KoSIT results).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import typing
from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from src.extract import cache_path, version_tag
from src.metrics import NOT_SCORED, canonical, field_matches, flatten
from src.normalize import normalize
from src.schema import Invoice

RESULTS = Path("eval/results")


def _models(tp):
    """All pydantic models inside a type annotation (Optional[X], list[X], ...)."""
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        yield tp
    for arg in typing.get_args(tp):
        yield from _models(arg)


def _is_list(tp) -> bool:
    return typing.get_origin(tp) is list or any(_is_list(a) for a in typing.get_args(tp))


def schema_paths(model: type[BaseModel] = Invoice, prefix: str = "") -> set[str]:
    """Every leaf field path in the schema, with list positions written as '#'."""
    paths: set[str] = set()
    for name, field in model.model_fields.items():
        path = f"{prefix}{name}"
        sub = next(_models(field.annotation), None)
        if sub is None:
            paths.add(path)
        else:
            paths |= schema_paths(sub, path + (".#." if _is_list(field.annotation) else "."))
    return paths


SCHEMA_PATHS = schema_paths()


def shape(key: str) -> str:
    """lines.3.quantity -> lines.#.quantity"""
    return re.sub(r"\.\d+(?=\.|$)", ".#", key)


def load_pred(model: str, invoice_id: str, text: str):
    cache = cache_path(model, invoice_id, text)
    if not cache.exists():
        return None
    raw = json.loads(cache.read_text(encoding="utf-8"))["data"]
    return normalize(raw) if raw else {}


def disagreements(a: dict, b: dict) -> list[str]:
    """Scored schema fields where two extractions differ (no ground truth involved)."""
    fa, fb = flatten(canonical(a)), flatten(canonical(b))
    keys = {
        k for k in fa.keys() | fb.keys()
        if shape(k) in SCHEMA_PATHS and k.rsplit(".", 1)[-1] not in NOT_SCORED
    }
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
    disagree_fields = Counter()          # counted once per invoice
    missing_checker = 0

    for r in rows:
        accepted = r["kosit"] == "accepted"
        correct = r["fully_automated"] == "True"
        silent = r["silent_error"] == "True"

        if accepted:
            alone["auto"] += 1
            alone["correct"] += correct
            alone["silent"] += silent

        checker = load_pred(args.checker, r["id"], args.text)
        if checker is None:
            missing_checker += 1
            agree = False
        else:
            diffs = disagreements(load_pred(args.primary, r["id"], args.text) or {}, checker)
            agree = not diffs
            for field in {shape(d) for d in diffs}:
                disagree_fields[field] += 1

        if accepted and agree:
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
        print("\n  invoices with a disagreement, by field:")
    for field, count in disagree_fields.most_common(10):
        print(f"    {count:>3}  {field}")


if __name__ == "__main__":
    main()