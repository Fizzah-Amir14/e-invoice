"""Did the repair loop help, or did it hide errors?

For every invoice that failed validation on the first attempt:
  fixed    accepted after repair, every scored field correct     -> real benefit
  hidden   accepted after repair, at least one field wrong      -> HARM: a caught error became silent
  failing  still rejected                                       -> human review, as before

Usage:  python -m src.repair_report --split dev --model openai/gpt-oss-120b
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from src.dataset import load_examples
from src.extract import cache_path, version_tag
from src.metrics import compare
from src.normalize import normalize

KINDS = ["fixed", "hidden", "failing", "not_run"]


def truth_dict(ex) -> dict:
    t = ex.truth
    return t.model_dump(mode="json") if hasattr(t, "model_dump") else t


def category(first_stage: str, detail: str) -> str:
    """Rough type of the first-attempt failure, from the validator message."""
    d = detail.lower()
    if first_stage == "kosit_rejected":
        return "kosit rule"
    if first_stage == "no_json":
        return "no json"
    if "iban" in d:
        return "iban checksum"
    if "bt-1" in d or "sum of vat" in d:
        return "totals"
    if "line" in d:
        return "lines"
    return "other"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True, choices=["dev", "test_seen", "test_heldout"])
    parser.add_argument("--model", default="openai/gpt-oss-120b")
    parser.add_argument("--text", default="pymupdf")
    args = parser.parse_args()

    run_dir = Path("data/runs") / args.split / version_tag(args.text) / args.model.replace("/", "_")
    with (run_dir / "repair.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    examples = {ex.id: ex for ex in load_examples(Path("data") / args.split, method=args.text)}

    sample = next(iter(examples.values()))                 # guard: truth must match itself
    correct, total, _ = compare(truth_dict(sample), truth_dict(sample))
    if correct != total:
        print(f"WARNING: truth vs itself = {correct}/{total}; the comparison is not reliable.")

    kinds = Counter()
    by_category: dict[str, Counter] = defaultdict(Counter)
    hidden_fields = Counter()

    for r in rows:
        if r["repair_stage"] == "not_run":
            kind = "not_run"
        elif r["repair_stage"] != "accepted":
            kind = "failing"
        else:
            cache = cache_path(args.model, f"{r['id']}__repair1", args.text)
            data = json.loads(cache.read_text(encoding="utf-8"))["data"]
            _, _, wrong = compare(truth_dict(examples[r["id"]]), normalize(data))
            kind = "hidden" if wrong else "fixed"
            for w in wrong:
                hidden_fields[w[0] if isinstance(w, (tuple, list)) else w] += 1
        kinds[kind] += 1
        by_category[category(r["first_stage"], r["first_detail"])][kind] += 1

    print(f"{args.split}, {args.model}: {len(rows)} invoices failed validation on the first attempt\n")
    print(f"  fixed    (accepted, all fields correct)        {kinds['fixed']}")
    print(f"  hidden   (accepted but wrong: caught -> silent) {kinds['hidden']}")
    print(f"  failing  (still rejected -> review)            {kinds['failing']}")
    if kinds["not_run"]:
        print(f"  not run  (daily limit)                        {kinds['not_run']}")

    print("\n  by type of first failure:   fixed  hidden  failing")
    for cat, c in sorted(by_category.items()):
        print(f"    {cat:<24} {c['fixed']:>5}  {c['hidden']:>6}  {c['failing']:>7}")
    if hidden_fields:
        print("\n  wrong fields in 'hidden' repairs:",
              ", ".join(f"{k} ({v})" for k, v in hidden_fields.most_common(8)))


if __name__ == "__main__":
    main()