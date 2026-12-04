"""Render invoice JSON files to PDFs, rotating through the layouts.

Usage:  python -m src.render
"""
from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import Page, sync_playwright

from src import formatting
from src.schema import Invoice

TEMPLATE_DIR = Path(__file__).parent / "templates"
LAYOUTS = ["classic", "modern", "compact", "erp", "letter", "freelancer"]

def make_env() -> Environment:
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR),
                      autoescape=select_autoescape(["html"]))
    env.filters.update(eur=formatting.eur, qty=formatting.qty, de_date=formatting.de_date,
                       iban=formatting.iban, unit=formatting.unit_label)
    return env


def layout_for(index: int) -> str:
    return LAYOUTS[(index - 1) % len(LAYOUTS)]


def browser_channel() -> str | None:
    # "msedge" locally; set BROWSER_CHANNEL="" on CI to use bundled Chromium
    return os.getenv("BROWSER_CHANNEL", "msedge") or None


def render_pdf(page: Page, env: Environment, inv: Invoice, layout: str, path: Path) -> None:
    html = env.get_template(f"{layout}.html").render(inv=inv)
    page.set_content(html)
    page.pdf(path=str(path), format="A4", print_background=True,
             margin={"top": "15mm", "bottom": "15mm", "left": "15mm", "right": "15mm"})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/synthetic/json"))
    parser.add_argument("--out", type=Path, default=Path("data/synthetic/pdf"))
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    env = make_env()
    files = sorted(args.data.glob("invoice_*.json"))
    rows = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        page = browser.new_page()
        for i, jf in enumerate(files, start=1):
            inv = Invoice.model_validate_json(jf.read_text(encoding="utf-8"))
            layout = layout_for(i)
            render_pdf(page, env, inv, layout, args.out / f"{jf.stem}.pdf")
            rows.append({"id": jf.stem, "layout": layout, "n_lines": len(inv.lines)})
        browser.close()

    manifest = args.data.parent / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "layout", "n_lines"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Rendered {len(rows)} PDFs to {args.out}; manifest at {manifest}")


if __name__ == "__main__":
    main()