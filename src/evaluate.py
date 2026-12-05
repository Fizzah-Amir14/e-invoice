"""Evaluate one model on one frozen split, from cached extractions (no API calls).

Usage:  python -m src.evaluate --split test_seen --model openai/gpt-oss-120b
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import tempfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pydantic import ValidationError

from src.extract import cache_path, version_tag
from src.kosit import daemon_available, validate, validate_bytes, validator_available
from src.metrics import compare, field_matches, scored
from src.normalize import normalize
from src.schema import Invoice
from src.ubl import build_ubl

DATA_ROOT = Path("data")
OUT_ROOT = Path("eval/results")


def _dec(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None


def arithmetic_ok(d: dict) -> bool:
    """Lines add up to the net total, VAT adds up, net + VAT = gross."""
    try:
        lines = [_dec(l.get("line_net_amount")) for l in d.get("lines") or []]
        vats = [_dec(v.get("tax_amount")) for v in d.get("vat_breakdown") or []]
        t = d.get("totals") or {}
        net, vat, gross = (_dec(t.get(k)) for k in ("total_without_vat", "total_vat", "total_with_vat"))
    except AttributeError:
        return False
    if not lines or None in lines + vats or None in (net, vat, gross):
        return False
    return sum(lines) == net and sum(vats) == vat and net + vat == gross


def line_f1(truth: dict, pred: dict) -> float:
    """A line counts as correct only if every scored field in it is correct."""
    t = {str(l["line_id"]): l for l in truth.get("lines", [])}
    p = {str(l.get("line_id")): l for l in (pred.get("lines") or []) if isinstance(l, dict)}
    if not t or not p:
        return 0.0
    correct = sum(
        1 for k, tl in t.items()
        if k in p and all(field_matches(f, v, p[k].get(f)) for f, v in tl.items() if f != "vat_category")
    )
    if correct == 0:
        return 0.0
    precision, recall = correct / len(p), correct / len(t)
    return 2 * precision * recall / (precision + recall)


def _rate(part: int, whole: int) -> float:
    return round(part / whole, 3) if whole else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True, choices=["dev", "test_seen", "test_heldout"])
    parser.add_argument("--model", required=True)
    parser.add_argument("--text", default="pymupdf")
    args = parser.parse_args()

    split_dir = DATA_ROOT / args.split
    with (split_dir / "manifest.csv").open(encoding="utf-8") as f:
        manifest = list(csv.DictReader(f))
    out = OUT_ROOT / args.split / version_tag(args.text) / args.model.replace("/", "_")
    out.mkdir(parents=True, exist_ok=True)

    rows, to_validate = [], {}
    field_counts = defaultdict(lambda: [0, 0])          # field -> [correct, total]

    for m in manifest:
        truth = json.loads((split_dir / "json" / f"{m['id']}.json").read_text(encoding="utf-8"))
        row = {"id": m["id"], "layout": m["layout"], "n_lines": int(m["n_lines"]), "status": "not_run",
               "fields_correct": 0, "fields_total": len(scored(truth)), "line_f1": 0.0,
               "arithmetic_ok": False, "schema_valid": False, "kosit": "", "fully_automated": False,
               "silent_error": False, "input_tokens": 0, "output_tokens": 0, "latency_s": ""}
        cache = cache_path(args.model, m["id"], args.text)
        if not cache.exists():
            rows.append(row)
            continue

        res = json.loads(cache.read_text(encoding="utf-8"))
        row.update(input_tokens=res["input_tokens"], output_tokens=res["output_tokens"],
                   latency_s=res["latency_s"], status="no_json" if res["data"] is None else "extracted")
        pred = normalize(res["data"]) if res["data"] else {}

        correct, total, wrong = compare(truth, pred)
        wrong_paths = {w[0] for w in wrong}
        for path in scored(truth):
            key = re.sub(r"\.\d+\.", ".*.", path)
            field_counts[key][1] += 1
            field_counts[key][0] += path not in wrong_paths
        row.update(fields_correct=correct, line_f1=round(line_f1(truth, pred), 3),
                   arithmetic_ok=arithmetic_ok(pred))

        try:
            inv = Invoice.model_validate(pred)
            row["schema_valid"] = True
            to_validate[m["id"]] = (row, build_ubl(inv), not wrong)
        except ValidationError:
            pass
        rows.append(row)

    # KoSIT: daemon if running (fast), otherwise one batch via the command line
    if to_validate and (daemon_available() or validator_available()):
        if daemon_available():
            results = [validate_bytes(xml, f"{i}.xml") for i, (_, xml, _) in to_validate.items()]
        else:
            with tempfile.TemporaryDirectory() as tmp:
                files = []
                for inv_id, (_, xml, _) in to_validate.items():
                    f = Path(tmp) / f"{inv_id}.xml"
                    f.write_bytes(xml)
                    files.append(f)
                results = validate(files, Path(tmp) / "reports")
        for (row, _, all_correct), res in zip(to_validate.values(), results):
            row["kosit"] = "accepted" if res.accepted else "rejected"
            row["fully_automated"] = res.accepted and all_correct
            row["silent_error"] = res.accepted and not all_correct

    # ---- summary -----------------------------------------------------------
    ran = [r for r in rows if r["status"] != "not_run"]
    n = len(ran)
    latencies = sorted(float(r["latency_s"]) for r in ran if r["latency_s"] != "")

    def block(rs):
        k = len(rs)
        return {
            "invoices": k,
            "kosit_accepted": _rate(sum(r["kosit"] == "accepted" for r in rs), k),
            "fully_automated": _rate(sum(r["fully_automated"] for r in rs), k),
            "silent_errors": _rate(sum(r["silent_error"] for r in rs), k),
            "field_accuracy": _rate(sum(r["fields_correct"] for r in rs), sum(r["fields_total"] for r in rs)),
            "line_f1": round(statistics.mean(r["line_f1"] for r in rs), 3) if rs else 0.0,
        }

    summary = {
        "split": args.split, "model": args.model, "text": args.text, "version": version_tag(args.text),
        "invoices_in_split": len(rows), "invoices_evaluated": n,
        **block(ran),
        "json_ok": _rate(sum(r["status"] == "extracted" for r in ran), n),
        "schema_valid": _rate(sum(r["schema_valid"] for r in ran), n),
        "arithmetic_ok": _rate(sum(r["arithmetic_ok"] for r in ran), n),
        "tokens_per_invoice": round(statistics.mean(r["input_tokens"] + r["output_tokens"] for r in ran)) if ran else 0,
        "latency_p50_s": round(statistics.median(latencies), 2) if latencies else None,
        "latency_p95_s": round(statistics.quantiles(latencies, n=20)[18], 2) if len(latencies) >= 2 else None,
        "per_layout": {l: block([r for r in ran if r["layout"] == l]) for l in sorted({r["layout"] for r in ran})},
    }

    with (out / "per_invoice.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    with (out / "per_field.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["field", "correct", "total", "accuracy"])
        for key, (c, t) in sorted(field_counts.items(), key=lambda kv: kv[1][0] / kv[1][1]):
            writer.writerow([key, c, t, round(c / t, 3)])
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # ---- print -------------------------------------------------------------
    if n < len(rows):
        print(f"INCOMPLETE: {n}/{len(rows)} invoices extracted. Finish the runs before reporting.\n")
    print(f"{args.model} on {args.split} ({summary['version']}, {n} invoices)")
    for key in ("kosit_accepted", "fully_automated", "silent_errors", "field_accuracy",
                "line_f1", "arithmetic_ok", "schema_valid"):
        print(f"  {key:<16} {summary[key]}")
    print(f"  tokens/invoice   {summary['tokens_per_invoice']}")
    print(f"  latency p50/p95  {summary['latency_p50_s']} / {summary['latency_p95_s']} s")
    print("\n  per layout:  accepted  automated  silent  field_acc")
    for layout, b in summary["per_layout"].items():
        print(f"  {layout:<12} {b['kosit_accepted']:>8} {b['fully_automated']:>10} "
              f"{b['silent_errors']:>7} {b['field_accuracy']:>10}")
    print(f"\n  weakest fields: see {out / 'per_field.csv'}")


if __name__ == "__main__":
    main()