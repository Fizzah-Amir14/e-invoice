# tests/test_templates.py
"""Every layout must print the key ground-truth values, or extraction is unfair."""
import pdfplumber
import pytest
from playwright.sync_api import sync_playwright

from src.formatting import eur
from src.generate import build_invoice, make_generators
from src.render import LAYOUTS, browser_channel, make_env, render_pdf


@pytest.mark.parametrize("layout", LAYOUTS)
def test_layout_shows_key_fields(layout, tmp_path):
    fake, rng = make_generators(7)
    inv = build_invoice(fake, rng, 1)
    pdf = tmp_path / f"{layout}.pdf"

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        page = browser.new_page()
        render_pdf(page, make_env(), inv, layout, pdf)
        browser.close()

    with pdfplumber.open(pdf) as doc:
        n_pages = len(doc.pages)
        text = "\n".join(page.extract_text() or "" for page in doc.pages)

    for value in [inv.number, inv.buyer_reference, inv.seller.vat_id,
                  inv.seller.name, inv.buyer.name, eur(inv.totals.total_with_vat)]:
        assert value in text, f"{layout}: '{value}' missing from PDF text"

    if len(inv.lines) <= 5:
        assert n_pages == 1, f"{layout}: short invoice spilled onto {n_pages} pages"