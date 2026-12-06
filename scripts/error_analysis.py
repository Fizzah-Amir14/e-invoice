"""Step 8: where do the silent errors come from?

Silent error = KoSIT accepted the invoice, but at least one scored field is wrong.
For each field: how many silent-error invoices it appears in, by layout, how often the
model simply left it out (None), how many invoices would become fully correct if only
that field were fixed, and one example.

Usage:  python -m scripts.error_analysis --model openai/gpt-oss-120b
Writes: eval/error_analysis_<model>.md
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

from src.agreement import load_pred, shape
from src.dataset import load_examples
from src.extract import version_tag
from src.metrics import canonical, compare, flatten

SPLITS = ["test_seen", "test_heldout"]


def short(v) -> str:
    s = repr(v)
    return s if len(s) <= 45 else s[:42] + "..."


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", default="openai/gpt-oss-120b")
    p.add_argument("--text", default="pymupdf")
    args = p.parse_args()

    in_silent = Counter()                       # field -> silent invoices with it wrong
    omitted = Counter()                         # field -> silent invoices where it was left out
    by_layout: dict[str, Counter] = defaultdict(Counter)
    only_error = Counter()                      # field -> silent invoices where it is the ONLY error
    examples: dict[str, tuple] = {}
    n_silent = n_total = 0
    layouts_seen = set()

    for split in SPLITS:
        per_invoice = (Path("eval/results") / split / version_tag(args.text)
                       / args.model.replace("/", "_") / "per_invoice.csv")
        with per_invoice.open(encoding="utf-8") as f:
            all_rows = [r for r in csv.DictReader(f) if r["status"] != "not_run"]
        n_total += len(all_rows)
        silent_rows = [r for r in all_rows if r["silent_error"] == "True"]
        exs = {ex.id: ex for ex in load_examples(Path("data") / split, method=args.text)}

        for r in silent_rows:
            ex = exs[r["id"]]
            truth = ex.truth.model_dump(mode="json") if hasattr(ex.truth, "model_dump") else ex.truth
            pred = load_pred(args.model, r["id"], args.text) or {}
            _, _, wrong = compare(truth, pred)
            keys = [w[0] if isinstance(w, (tuple, list)) else w for w in wrong]
            fields = {shape(k) for k in keys}
            if not fields:
                continue
            n_silent += 1
            layouts_seen.add(r["layout"])
            ft, fp = flatten(canonical(truth)), flatten(canonical(pred))
            for fld in fields:
                in_silent[fld] += 1
                by_layout[fld][r["layout"]] += 1
            for fld in {shape(k) for k in keys if fp.get(k) is None}:
                omitted[fld] += 1
            if len(fields) == 1:
                only_error[next(iter(fields))] += 1
            for k in keys:
                fld = shape(k)
                if fld not in examples:
                    examples[fld] = (r["id"], r["layout"], ft.get(k), fp.get(k))

    layouts = sorted(layouts_seen)
    top = in_silent.most_common(15)
    out = [f"# Error analysis: {args.model}, {' + '.join(SPLITS)}\n",
           f"{n_silent} of {n_total} invoices are silent errors "
           f"(accepted by KoSIT, at least one field wrong).\n",
           "| field | silent invoices with it wrong | share | omitted (None) | "
           + " | ".join(layouts) + " | fully correct if only this field were fixed |",
           "|---|---|---|---|" + "---|" * len(layouts) + "---|"]
    for fld, n in top:
        per = " | ".join(str(by_layout[fld][l]) for l in layouts)
        out.append(f"| {fld} | {n} | {n / n_silent:.0%} | {omitted[fld]} | {per} | {only_error[fld]} |")

    single = sum(only_error.values())
    best3 = only_error.most_common(3)
    gain = sum(v for _, v in best3)
    total_wrong = sum(in_silent.values())
    out.append(f"\n{single} of {n_silent} silent-error invoices have exactly one wrong field.")
    out.append(f"{sum(omitted.values())} of {total_wrong} wrong fields are omissions "
               f"(the model returned None for a value printed on the invoice).")
    out.append(f"Fixing only {', '.join(f for f, _ in best3)} would make {gain} more invoices "
               f"fully correct (upper bound; single-error invoices only).\n")
    out.append("## Examples (expected -> extracted)\n")
    out.append("| field | invoice | layout | expected | extracted |")
    out.append("|---|---|---|---|---|")
    for fld, _ in in_silent.most_common(10):
        inv, lay, exp, got = examples[fld]
        out.append(f"| {fld} | {inv} | {lay} | `{short(exp)}` | `{short(got)}` |")

    text = "\n".join(out) + "\n"
    path = Path(f"eval/error_analysis_{args.model.split('/')[-1]}.md")
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"Written: {path}")


if __name__ == "__main__":
    main()