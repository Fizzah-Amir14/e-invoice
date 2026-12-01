from pathlib import Path

from playwright.sync_api import sync_playwright

from src import extract, service
from src.generate import build_invoice, make_generators
from src.render import browser_channel, make_env, render_pdf


def test_convert_pdf_end_to_end(monkeypatch, tmp_path):
    fake, rng = make_generators(31)
    inv = build_invoice(fake, rng, 1)
    pdf = tmp_path / "invoice.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        render_pdf(browser.new_page(), make_env(), inv, "classic", pdf)
        browser.close()

    # fake LLM: returns the correct answer, so any failure is in our own code
    monkeypatch.setattr(extract, "call_llm", lambda m, s, u: (inv.model_dump_json(), 10, 10))
    monkeypatch.setattr(extract, "CACHE_DIR", tmp_path / "cache")

    res = service.convert_pdf(Path(pdf))
    assert res.xml is not None
    assert res.stage in ("accepted", "xml_built"), res.errors