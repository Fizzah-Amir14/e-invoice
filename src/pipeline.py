"""End-to-end: invoice text -> LLM -> normalise -> Invoice -> XRechnung XML -> KoSIT.

Usage:  python -m src.pipeline --model openai/gpt-oss-120b --split dev --text pymupdf --limit 20
        add --repair to give each invoice that failed validation ONE second attempt,
        with the validator's messages as feedback (step 5).
"""
from __future__ import annotations

import argparse
import csv
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pydantic import ValidationError

from src.dataset import Example, load_examples
from src.extract import Result, extract, extract_from_text, version_tag
from src.kosit import validate, validator_available
from src.normalize import normalize
from src.schema import Invoice
from src.ubl import build_ubl

RUNS = Path("data/runs")
STAGES = ["api_failed", "no_json", "schema_invalid", "kosit_rejected", "accepted"]
REPAIRABLE = {"no_json", "schema_invalid", "kosit_rejected"}
MAX_FEEDBACK_ERRORS = 10

# Fixed before measuring. Feedback = validator messages only; ground truth is never used.
REPAIR_PROMPT = """Your previous answer:
{previous}

It failed these validation checks:
{errors}

Read the invoice text again and return the complete corrected JSON object.
Copy every value exactly as printed on the invoice. Do not change a value only to make
a check pass: if the invoice itself is inconsistent, keep the printed values."""


@dataclass
class Row:
    id: str
    layout: str
    stage: str          # one of STAGES
    detail: str = ""


@dataclass
class Outcome:
    stage: str
    detail: str = ""
    errors: list[str] = field(default_factory=list)   # full messages, used as repair feedback
    xml: Path | None = None


def is_daily_limit(e: Exception) -> bool:
    return "per day" in str(e)


def check(result: Result, xml_path: Path) -> Outcome:
    """JSON -> schema -> XML. KoSIT runs later, in one batch."""
    if result.data is None:
        msg = result.error or "The answer was not valid JSON."
        return Outcome("no_json", msg[:200], [msg])
    try:
        inv = Invoice.model_validate(normalize(result.data))
    except ValidationError as e:
        msgs = [f"{'.'.join(str(p) for p in err['loc']) or '(invoice)'}: {err['msg']}"
                for err in e.errors()]
        return Outcome("schema_invalid", f"{e.error_count()} errors; first: {msgs[0]}"[:200], msgs)
    xml_path.write_bytes(build_ubl(inv))
    return Outcome("built", xml=xml_path)


def run_kosit(outcomes: dict[str, Outcome], report_dir: Path) -> None:
    built = [o for o in outcomes.values() if o.stage == "built"]
    if not built:
        return
    if not validator_available():
        for o in built:
            o.stage, o.detail = "not_validated", "KoSIT validator not available"
        return
    for o, res in zip(built, validate([o.xml for o in built], report_dir)):
        if res.accepted:
            o.stage = "accepted"
        else:
            o.stage, o.detail, o.errors = "kosit_rejected", "; ".join(res.errors[:2])[:200], list(res.errors)


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> Path:
    try:
        f = path.open("w", newline="", encoding="utf-8")
    except PermissionError:                       # open in Excel or locked by OneDrive
        path = path.with_name(f"{path.stem}_{int(time.time())}.csv")
        print(f"File is locked - writing to {path.name} instead")
        f = path.open("w", newline="", encoding="utf-8")
    with f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def run_repair(examples: list[Example], first: dict[str, Outcome], model: str, run_dir: Path) -> None:
    failed = [ex for ex in examples if first[ex.id].stage in REPAIRABLE]
    print(f"\nRepair: {len(failed)} invoices failed validation and get one second attempt")
    xml_dir = run_dir / "xml_repair"
    xml_dir.mkdir(parents=True, exist_ok=True)
    second: dict[str, Outcome] = {}

    for i, ex in enumerate(failed, start=1):
        print(f"[repair {i}/{len(failed)}] {ex.id} ...", flush=True)
        o = first[ex.id]
        previous = extract(ex, model).raw or "(empty)"          # from cache, no API call
        errors = "\n".join(f"- {m}" for m in (o.errors or [o.detail])[:MAX_FEEDBACK_ERRORS])
        feedback = REPAIR_PROMPT.format(previous=previous, errors=errors)
        try:
            r = extract_from_text(ex.text, model, f"{ex.id}__repair1", ex.text_method, feedback=feedback)
        except Exception as e:
            if is_daily_limit(e):
                print(f"\nDaily token limit reached during repair at {ex.id}. Run again tomorrow.\n")
                break
            second[ex.id] = Outcome("api_failed", str(e)[:200])
            continue
        second[ex.id] = check(r, xml_dir / f"{ex.id}.xml")

    run_kosit(second, run_dir / "reports_repair")

    rows = []
    for ex in failed:
        s = second.get(ex.id, Outcome("not_run"))
        rows.append({"id": ex.id, "layout": ex.layout,
                     "first_stage": first[ex.id].stage, "first_detail": first[ex.id].detail,
                     "repair_stage": s.stage, "repair_detail": s.detail})
    path = write_csv(run_dir / "repair.csv", rows,
                     ["id", "layout", "first_stage", "first_detail", "repair_stage", "repair_detail"])

    c = Counter(r["repair_stage"] for r in rows)
    print(f"  accepted after repair: {c['accepted']}/{len(rows)}")
    print(f"  still failing:         {len(rows) - c['accepted'] - c['not_run']}/{len(rows)}")
    if c["not_run"]:
        print(f"  not run (daily limit): {c['not_run']}")
    print(f"  Details: {path}")
    print("  Accepted is not correct: run src.repair_report to see how many repairs are really right.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--text", choices=["pdfplumber", "pymupdf"], default="pdfplumber")
    parser.add_argument("--split", choices=["dev", "test_seen", "test_heldout"], default=None,
                        help="evaluate one frozen split from data/<split>/")
    parser.add_argument("--repair", action="store_true",
                        help="one second attempt with validator feedback for failed invoices")
    args = parser.parse_args()

    data_dir = Path("data") / args.split if args.split else Path("data/synthetic")
    examples = load_examples(data_dir, method=args.text)[: args.limit]
    run_dir = RUNS / (args.split or "synthetic") / version_tag(args.text) / args.model.replace("/", "_")
    if args.split and args.split.startswith("test"):
        print(f"TEST SPLIT '{args.split}': report these numbers; never tune the prompt on them.\n")
    xml_dir = run_dir / "xml"
    xml_dir.mkdir(parents=True, exist_ok=True)

    first: dict[str, Outcome] = {}
    stopped = False
    for i, ex in enumerate(examples, start=1):
        print(f"[{i}/{len(examples)}] {ex.id} ...", flush=True)
        try:
            r = extract(ex, args.model)
        except Exception as e:
            if is_daily_limit(e):
                print(f"\nDaily token limit reached at {ex.id}. Stopping; run the same command "
                      f"tomorrow and the cache continues from here.\n")
                stopped = True
                break
            first[ex.id] = Outcome("api_failed", str(e)[:200])
            continue
        first[ex.id] = check(r, xml_dir / f"{ex.id}.xml")

    run_kosit(first, run_dir / "reports")

    done = [ex for ex in examples if ex.id in first]
    rows = [Row(ex.id, ex.layout, first[ex.id].stage, first[ex.id].detail) for ex in done]
    results_path = write_csv(run_dir / "results.csv", [asdict(r) for r in rows],
                             ["id", "layout", "stage", "detail"])

    n = len(done)
    c = Counter(row.stage for row in rows)
    json_ok = n - c["api_failed"] - c["no_json"]
    schema_ok = json_ok - c["schema_invalid"]
    print(f"\n{args.model}  ({version_tag(args.text)}, text: {args.text}, {n} invoices)")
    if stopped:
        print(f"  NOT RUN (daily limit): {len(examples) - n} invoices - numbers below cover {n} only")
    print(f"  Extracted JSON:        {json_ok}/{n}")
    print(f"  Passed schema checks:  {schema_ok}/{n}")
    print(f"  Accepted by KoSIT:     {c['accepted']}/{n}")
    for layout in sorted({ex.layout for ex in done}):
        total = sum(1 for ex in done if ex.layout == layout)
        ok = sum(1 for row in rows if row.layout == layout and row.stage == "accepted")
        print(f"     {layout:<10} {ok}/{total}")

    print("\nFailures:")
    for row in rows:
        if row.stage != "accepted":
            print(f"  {row.id} [{row.layout}] {row.stage}: {row.detail}")
    print(f"\nDetails: {results_path}")

    if args.repair:
        if stopped:
            print("\nRepair skipped: the daily limit is reached. Run again with --repair tomorrow.")
        else:
            run_repair(done, first, args.model, run_dir)


if __name__ == "__main__":
    main()