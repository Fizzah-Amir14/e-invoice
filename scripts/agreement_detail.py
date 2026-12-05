"""Show exactly which fields the two models disagree on, with example values."""
import argparse
import csv
import re
from collections import Counter, defaultdict

from src.agreement import RESULTS, disagreements, load_pred
from src.extract import version_tag
from src.metrics import canonical, flatten


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--split", required=True)
    p.add_argument("--primary", default="openai/gpt-oss-120b")
    p.add_argument("--checker", default="openai/gpt-oss-20b")
    p.add_argument("--text", default="pymupdf")
    p.add_argument("--top", type=int, default=15)
    args = p.parse_args()

    per_invoice = (RESULTS / args.split / version_tag(args.text)
                   / args.primary.replace("/", "_") / "per_invoice.csv")
    with per_invoice.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["status"] != "not_run"]

    counts, examples = Counter(), defaultdict(list)
    for r in rows:
        a = load_pred(args.primary, r["id"], args.text)
        b = load_pred(args.checker, r["id"], args.text)
        if a is None or b is None:
            continue
        fa, fb = flatten(canonical(a)), flatten(canonical(b))
        for d in disagreements(a, b):
            key = re.sub(r"\.\d+(?=\.|$)", ".#", d)      # lines.3.quantity -> lines.#.quantity
            counts[key] += 1
            if len(examples[key]) < 2:
                examples[key].append((r["id"], fa.get(d), fb.get(d)))

    pa, pb = args.primary.split("/")[-1], args.checker.split("/")[-1]
    for key, n in counts.most_common(args.top):
        print(f"{n:>3}  {key}")
        for inv, va, vb in examples[key]:
            print(f"       {inv}: {pa}={va!r}   {pb}={vb!r}")


if __name__ == "__main__":
    main()