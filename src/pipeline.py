"""End-to-end: invoice text -> LLM -> normalise -> Invoice -> XRechnung XML -> KoSIT.

Usage:  python -m src.pipeline --model openai/gpt-oss-120b --limit 10
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import ValidationError

from src.dataset import load_examples
from src.extract import extract, version_tag
from src.kosit import validate, validator_available
from src.normalize import normalize
from src.schema import Invoice
from src.ubl import build_ubl

RUNS = Path("data/runs")
STAGES = ["api_failed", "no_json", "schema_invalid", "kosit_rejected", "accepted"]


@dataclass
class Row:
    id: str
    layout: str
    stage: str          # one of STAGES
    detail: str = ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--text", choices=["pdfplumber", "pymupdf"], default="pdfplumber")
    parser.add_argument("--split", choices=["dev", "test_seen", "test_heldout"], default=None,
                        help="evaluate one frozen split from data/<split>/")
    args = parser.parse_args()

    data_dir = Path("data") / args.split if args.split else Path("data/synthetic")
    examples = load_examples(data_dir, method=args.text)[: args.limit]
    run_dir = RUNS / (args.split or "synthetic") / version_tag(args.text) / args.model.replace("/", "_")
    if args.split and args.split.startswith("test"):
        print(f"TEST SPLIT '{args.split}': report these numbers; never tune the prompt on them.\n")
    xml_dir = run_dir / "xml"
    xml_dir.mkdir(parents=True, exist_ok=True)

    rows: list[Row] = []
    built = {}                                   # id -> (example, xml path)

    for i, ex in enumerate(examples, start=1):
        print(f"[{i}/{len(examples)}] {ex.id} ...", flush=True)
        try:
            r = extract(ex, args.model)
        except Exception as e:
            rows.append(Row(ex.id, ex.layout, "api_failed", str(e)[:200]))
            continue
        if r.data is None:
            rows.append(Row(ex.id, ex.layout, "no_json", r.error or ""))
            continue
        try:
            inv = Invoice.model_validate(normalize(r.data))
        except ValidationError as e:
            first = e.errors()[0]
            loc = ".".join(str(p) for p in first["loc"]) or "(invoice)"
            rows.append(Row(ex.id, ex.layout, "schema_invalid",
                            f"{e.error_count()} errors; first: {loc}: {first['msg']}"[:200]))
            continue
        path = xml_dir / f"{ex.id}.xml"
        path.write_bytes(build_ubl(inv))
        built[ex.id] = (ex, path)

    if built and validator_available():
        results = validate([p for _, p in built.values()], run_dir / "reports")
        for (ex, _), res in zip(built.values(), results):
            if res.accepted:
                rows.append(Row(ex.id, ex.layout, "accepted"))
            else:
                rows.append(Row(ex.id, ex.layout, "kosit_rejected", "; ".join(res.errors[:2])[:200]))

    rows.sort(key=lambda row: row.id)
    results_path = run_dir / "results.csv"
    try:
        f = results_path.open("w", newline="", encoding="utf-8")
    except PermissionError:                       # file open in Excel or locked by OneDrive
        results_path = run_dir / f"results_{int(time.time())}.csv"
        print(f"results.csv is locked - writing to {results_path.name} instead")
        f = results_path.open("w", newline="", encoding="utf-8")
    with f:
        writer = csv.DictWriter(f, fieldnames=["id", "layout", "stage", "detail"])
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)

    n = len(examples)
    c = Counter(row.stage for row in rows)
    json_ok = n - c["api_failed"] - c["no_json"]
    schema_ok = json_ok - c["schema_invalid"]
    print(f"\n{args.model}  ({version_tag(args.text)}, text: {args.text}, {n} invoices)")
    print(f"  Extracted JSON:        {json_ok}/{n}")
    print(f"  Passed schema checks:  {schema_ok}/{n}")
    print(f"  Accepted by KoSIT:     {c['accepted']}/{n}")
    for layout in sorted({ex.layout for ex in examples}):
        total = sum(1 for ex in examples if ex.layout == layout)
        ok = sum(1 for row in rows if row.layout == layout and row.stage == "accepted")
        print(f"     {layout:<8} {ok}/{total}")
    print("\nFailures:")
    for row in rows:
        if row.stage != "accepted":
            print(f"  {row.id} [{row.layout}] {row.stage}: {row.detail}")
        print(f"\nDetails: {results_path}")

        print("\nFailures:")
    for row in rows:
        if row.stage != "accepted":
            print(f"  {row.id} [{row.layout}] {row.stage}: {row.detail}")
    print(f"\nDetails: {results_path}")



if __name__ == "__main__":
    main()