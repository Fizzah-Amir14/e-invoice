"""Build the frozen evaluation splits.

Usage:  python -m src.splits

Each split has its own seed, its own layouts and its own folder, so the sets can
never mix. The held-out layouts are never used for development. eval/splits.json
records the configuration and a fingerprint of every split's ground truth; it is
committed, so any later change to a test set is visible in git.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from src.generate import build_invoice, make_generators
from src.render import browser_channel, make_env, render_pdf

SEEN = ["classic", "modern", "compact", "erp"]
HELD_OUT = ["letter", "freelancer"]          # fixed 4 Dec 2026, before any run on them

SPLITS = {
    "dev":          {"seed": 1001, "n": 60, "layouts": SEEN,     "prefix": "dev"},
    "test_seen":    {"seed": 2002, "n": 60, "layouts": SEEN,     "prefix": "ts"},
    "test_heldout": {"seed": 3003, "n": 60, "layouts": HELD_OUT, "prefix": "th"},
}
DATA_ROOT = Path("data")
RECORD = Path("eval/splits.json")


def build_split(name: str, cfg: dict, page, env, root: Path = DATA_ROOT) -> dict:
    out = root / name
    (out / "json").mkdir(parents=True, exist_ok=True)
    (out / "pdf").mkdir(parents=True, exist_ok=True)

    fake, rng = make_generators(cfg["seed"])
    rows, digest = [], hashlib.sha256()
    for i in range(1, cfg["n"] + 1):
        inv = build_invoice(fake, rng, i)
        inv_id = f"{cfg['prefix']}_{i:04d}"
        layout = cfg["layouts"][(i - 1) % len(cfg["layouts"])]
        truth = inv.model_dump_json(indent=2)
        (out / "json" / f"{inv_id}.json").write_text(truth, encoding="utf-8")
        render_pdf(page, env, inv, layout, out / "pdf" / f"{inv_id}.pdf")
        rows.append({"id": inv_id, "layout": layout, "n_lines": len(inv.lines)})
        digest.update(truth.encode("utf-8"))

    with (out / "manifest.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "layout", "n_lines"])
        writer.writeheader()
        writer.writerows(rows)

    per_layout = {l: sum(1 for r in rows if r["layout"] == l) for l in cfg["layouts"]}
    long_invoices = sum(1 for r in rows if r["n_lines"] >= 18)
    print(f"{name:<13} {len(rows)} invoices  {per_layout}  ({long_invoices} two-page)")
    return {**cfg, "per_layout": per_layout, "sha256": digest.hexdigest()}


def main() -> None:
    record = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        page = browser.new_page()
        env = make_env()
        for name, cfg in SPLITS.items():
            record[name] = build_split(name, cfg, page, env)
        browser.close()

    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(f"\nFingerprints written to {RECORD} (commit this file)")


if __name__ == "__main__":
    main()