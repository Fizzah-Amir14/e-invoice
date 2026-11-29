import csv

from playwright.sync_api import sync_playwright

from src.dataset import load_examples
from src.formatting import eur
from src.generate import build_invoice, make_generators
from src.render import browser_channel, layout_for, make_env, render_pdf


def _build_dataset(root, n=3):
    (root / "json").mkdir()
    (root / "pdf").mkdir()
    fake, rng = make_generators(11)
    env = make_env()
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        page = browser.new_page()
        for i in range(1, n + 1):
            inv = build_invoice(fake, rng, i)
            stem = f"invoice_{i:04d}"
            (root / "json" / f"{stem}.json").write_text(inv.model_dump_json(), encoding="utf-8")
            render_pdf(page, env, inv, layout_for(i), root / "pdf" / f"{stem}.pdf")
            rows.append({"id": stem, "layout": layout_for(i), "n_lines": len(inv.lines)})
        browser.close()
    with (root / "manifest.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "layout", "n_lines"])
        writer.writeheader()
        writer.writerows(rows)


def test_loader_returns_matching_pairs(tmp_path):
    _build_dataset(tmp_path)
    examples = load_examples(tmp_path)

    assert len(examples) == 3
    assert {e.layout for e in examples} == {"classic", "modern", "compact"}
    for e in examples:
        assert e.text.strip(), f"{e.id}: empty text"
        assert e.truth.number in e.text
        assert eur(e.truth.totals.total_with_vat) in e.text
        
def test_pymupdf_text_contains_key_values(tmp_path):
    _build_dataset(tmp_path)
    examples = load_examples(tmp_path, method="pymupdf")
    for e in examples:
        assert e.text_method == "pymupdf"
        assert e.truth.number in e.text