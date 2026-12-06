"""For each repaired invoice: what changed between the first attempt and the repair?

Usage:  python -m scripts.repair_diff --split dev --model openai/gpt-oss-20b
"""
import argparse
import csv
import json
from pathlib import Path

from src.extract import cache_path, version_tag
from src.metrics import canonical, flatten
from src.normalize import normalize


def load(model: str, key: str, text: str):
    path = cache_path(model, key, text)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))["data"]
    if not data:
        return {}
    try:
        return flatten(canonical(normalize(data)))
    except Exception:                       # malformed output: compare the raw JSON instead
        return flatten(canonical(data))


def short(v) -> str:
    s = repr(v)
    return s if len(s) <= 40 else s[:37] + "..."


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--split", default="dev")
    p.add_argument("--model", default="openai/gpt-oss-20b")
    p.add_argument("--text", default="pymupdf")
    args = p.parse_args()

    run_dir = Path("data/runs") / args.split / version_tag(args.text) / args.model.replace("/", "_")
    with (run_dir / "repair.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    identical = 0
    for r in rows:
        a = load(args.model, r["id"], args.text)
        b = load(args.model, f"{r['id']}__repair1", args.text)
        print(f"\n{r['id']} [{r['layout']}]")
        print(f"  first : {r['first_stage']}: {r['first_detail'][:110]}")
        print(f"  repair: {r['repair_stage']}: {r['repair_detail'][:110]}")
        if a is None or b is None:
            print("  (no cached answer to compare)")
            continue
        changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        if not changed:
            identical += 1
            print("  changed: NOTHING - the repair returned the same answer")
            continue
        print(f"  changed ({len(changed)} fields):")
        for k in changed[:6]:
            print(f"    {k}: {short(a.get(k))} -> {short(b.get(k))}")
        if len(changed) > 6:
            print(f"    ... and {len(changed) - 6} more")

    print(f"\n{identical} of {len(rows)} repairs returned exactly the same answer.")


if __name__ == "__main__":
    main()