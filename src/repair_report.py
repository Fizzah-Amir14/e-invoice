"""Did the repair loop help, or did it hide errors?

For every invoice that failed validation on the first attempt:
  fixed       accepted after repair, every scored field correct
  pre-existing accepted, but wrong in a field that was ALREADY wrong in attempt 1
              (an error the validator cannot see; repair did not cause it)
  introduced  accepted, and repair made a CORRECT field wrong (real harm: fudging)
  failing     still rejected -> human review, as before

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

KINDS = ["fixed", "pre-existing", "introduced", "failing"]


def truth_dict(ex) -> dict:
    t = ex.truth
    return t.model_dump(mode="json") if hasattr(t, "model_dump") else t


def wrong_fields(truth: dict, data) -> set[str]:
    if not data:
        return {"(no data)"}
    try:
        _, _, wrong = compare(truth, normalize(data))
    except Exception:
        return {"(unreadable)"}
    return {w[0] if isinstance(w, (tuple, list)) else w for w in wrong}


def load_data(model: str, key: str, text: str):
    path = cache_path(model, key, text)
    return json.loads(path.read_text(encoding="utf-8"))["data"] if path.exists() else None


def category(first_stage: str, detail: str) -> str:
    """Rough type of the first-attempt failure, from the validator message."""
    d = detail.lower()
    if first_stage == "kosit_rejected":
        return "kosit rule"
    if first_stage == "no_json":
        return "no json"
    if "iban" in d:
        return "iban checksum"
    if "bt-1" in d or "sum of vat" in d or "tax amount" in d:
        return "totals / vat"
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
    field_counts = {"pre-existing": Counter(), "introduced": Counter()}

    for r in rows:
        if r["repair_stage"] == "not_run":
            kinds["not_run"] += 1
            continue
        if r["repair_stage"] != "accepted":
            kind = "failing"
        else:
            truth = truth_dict(examples[r["id"]])
            after = wrong_fields(truth, load_data(args.model, f"{r['id']}__repair1", args.text))
            before = wrong_fields(truth, load_data(args.model, r["id"], args.text))
            introduced = after - before
            if not after:
                kind = "fixed"
            elif introduced:
                kind = "introduced"
                field_counts["introduced"].update(introduced)
            else:
                kind = "pre-existing"
                field_counts["pre-existing"].update(after)
        kinds[kind] += 1
        by_category[category(r["first_stage"], r["first_detail"])][kind] += 1

    done = len(rows) - kinds["not_run"]
    print(f"{args.split}, {args.model}: {len(rows)} invoices failed validation on the first attempt"
          + (f" ({kinds['not_run']} not run yet: daily limit)" if kinds["not_run"] else ""))
    print(f"\n  fixed         accepted, all fields correct                    {kinds['fixed']}")
    print(f"  pre-existing  accepted, wrong field already wrong in attempt 1  {kinds['pre-existing']}")
    print(f"  introduced    accepted, repair made a correct field wrong      {kinds['introduced']}")
    print(f"  failing       still rejected -> review                        {kinds['failing']}")
    print(f"  (of {done} repaired)")

    print("\n  by type of first failure:   fixed  pre-ex  introd  failing")
    for cat, c in sorted(by_category.items()):
        print(f"    {cat:<24} {c['fixed']:>5}  {c['pre-existing']:>6}  {c['introduced']:>6}  {c['failing']:>7}")
    for name, counts in field_counts.items():
        if counts:
            print(f"\n  wrong fields ({name}):", ", ".join(f"{k} ({v})" for k, v in counts.most_common(8)))


if __name__ == "__main__":
    main()