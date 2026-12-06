"""Step 6: one comparison table across models and splits, from the evaluation results.

Reads eval/results/<split>/<version>/<model>/summary.json and the token counts in
data/cache (exact input/output split). Writes eval/comparison.md.

Usage:  python -m scripts.compare_table
"""
from __future__ import annotations

import json
from pathlib import Path

from src.extract import CACHE_DIR, version_tag

TEXT = "pymupdf"
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
SPLITS = {"test_seen": "ts_", "test_heldout": "th_"}

# USD per 1M tokens (input, output). CHECK THESE in the Groq console before publishing.
# Reported Groq pricing-page change on 1 Dec 2026 (was 0.15/0.60 and 0.075/0.30).
PRICES = {
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
}
PRICES_AS_OF = "Dec 2026"


def token_split(model: str, prefix: str) -> tuple[float, float, int]:
    """Mean input and output tokens per invoice, first attempts only."""
    folder = CACHE_DIR / version_tag(TEXT) / model.replace("/", "_")
    files = [p for p in folder.glob(f"{prefix}*.json") if "__" not in p.stem]
    if not files:
        return 0.0, 0.0, 0
    ins = outs = 0
    for p in files:
        r = json.loads(p.read_text(encoding="utf-8"))
        ins += r["input_tokens"]
        outs += r["output_tokens"]
    return ins / len(files), outs / len(files), len(files)


def main() -> None:
    rows = []
    for split, prefix in SPLITS.items():
        for model in MODELS:
            path = (Path("eval/results") / split / version_tag(TEXT)
                    / model.replace("/", "_") / "summary.json")
            if not path.exists():
                print(f"missing: {path} (run src.evaluate first)")
                continue
            s = json.loads(path.read_text(encoding="utf-8"))
            tin, tout, _ = token_split(model, prefix)
            pin, pout = PRICES[model]
            cost_1000 = 1000 * (tin * pin + tout * pout) / 1_000_000
            rows.append({
                "split": split.replace("test_", ""),
                "model": model.split("/")[-1],
                "n": s["invoices_evaluated"],
                "kosit": s["kosit_accepted"],
                "auto": s["fully_automated"],
                "silent": s["silent_errors"],
                "field": s["field_accuracy"],
                "f1": s["line_f1"],
                "tokens": f"{tin:,.0f} / {tout:,.0f}",
                "cost": cost_1000,
                "latency": f"{s['latency_p50_s']:.1f} / {s['latency_p95_s']:.1f}",
            })

    header = ("| layouts | model | n | KoSIT accepted | fully correct | silent errors "
              "| field accuracy | line F1 | tokens in / out | USD per 1,000 invoices "
              "| latency p50 / p95 (s) |")
    lines = [header, "|" + "---|" * 11]
    for r in rows:
        lines.append(
            f"| {r['split']} | {r['model']} | {r['n']} | {r['kosit']:.0%} | {r['auto']:.0%} "
            f"| {r['silent']:.0%} | {r['field']:.1%} | {r['f1']:.3f} | {r['tokens']} "
            f"| {r['cost']:.2f} | {r['latency']} |"
        )
    note = (f"\nSilent errors = accepted by KoSIT but at least one field wrong. Prices: Groq "
            f"on-demand list prices ({PRICES_AS_OF}); "
            + ", ".join(f"{m.split('/')[-1]} ${i}/${o} per 1M tokens in/out"
                        for m, (i, o) in PRICES.items())
            + ". Latency measured on the Groq free tier, including rate-limit queueing.\n")
    table = "\n".join(lines) + "\n" + note
    Path("eval/comparison.md").write_text("# Model comparison\n\n" + table, encoding="utf-8")
    print(table)


if __name__ == "__main__":
    main()