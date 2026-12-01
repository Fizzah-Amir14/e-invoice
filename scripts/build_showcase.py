"""Build a static showcase page from real pipeline results on the demo samples.

Usage:  python -m scripts.build_showcase      (then open showcase/index.html)
"""
import json
from decimal import Decimal
from pathlib import Path

import pymupdf
from dotenv import load_dotenv
from jinja2 import Environment

from src.schema import Invoice
from src.service import DEFAULT_MODEL, DEFAULT_TEXT_METHOD, convert_pdf

load_dotenv()

OUT = Path("showcase")
TRUTH = Path("data/synthetic/json")
SAMPLES = {"classic": "invoice_0001", "modern": "invoice_0002", "compact": "invoice_0003"}
GITHUB = "https://github.com/Fizzah-Amir14/e-invoice"


def flatten(value, prefix=""):
    """{'seller': {'name': 'X'}} -> {'seller.name': 'X'}"""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            out.update(flatten(v, f"{prefix}{k}."))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out.update(flatten(v, f"{prefix}{i}."))
    else:
        out[prefix[:-1]] = value
    return out


def norm(v):
    """Compare 19 with '19.00' and '2026-03-17' with itself."""
    if v is None:
        return None
    try:
        return str(Decimal(str(v)).normalize())
    except Exception:
        return str(v).strip()


def compare(truth: dict, pred: dict | None):
    t, p = flatten(truth), flatten(pred or {})
    wrong = [(k, t[k], p.get(k)) for k in t if norm(t[k]) != norm(p.get(k))]
    return len(t) - len(wrong), len(t), wrong


def first_page_png(pdf: Path, png: Path) -> None:
    with pymupdf.open(pdf) as doc:
        doc[0].get_pixmap(dpi=110).save(png)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    cards = []
    for layout, invoice_id in SAMPLES.items():
        pdf = Path("demo/samples") / f"{layout}.pdf"
        res = convert_pdf(pdf)
        truth = Invoice.model_validate_json(
            (TRUTH / f"{invoice_id}.json").read_text(encoding="utf-8")).model_dump(mode="json")
        correct, total, wrong = compare(truth, res.data)

        first_page_png(pdf, OUT / f"{layout}.png")
        if res.xml:
            (OUT / f"{layout}.xml").write_bytes(res.xml)
        cards.append({
            "layout": layout, "stage": res.stage, "latency": res.latency_s,
            "correct": correct, "total": total, "wrong": wrong,
            "errors": res.errors, "warnings": res.warnings,
            "json": json.dumps(res.data, indent=2, ensure_ascii=False),
            "xml": res.xml.decode("utf-8") if res.xml else "",
        })
        print(f"{layout}: {res.stage}, {correct}/{total} fields correct")

    env = Environment(autoescape=True)
    html = env.from_string(TEMPLATE).render(cards=cards, model=DEFAULT_MODEL,
                                            text_method=DEFAULT_TEXT_METHOD, github=GITHUB)
    (OUT / "index.html").write_text(html, encoding="utf-8")
    (OUT / "README.md").write_text(SPACE_README, encoding="utf-8")
    print(f"Wrote {OUT / 'index.html'}")


SPACE_README = """---
title: Rechnung2X
emoji: 🧾
colorFrom: blue
colorTo: gray
sdk: static
short_description: German PDF invoices to validated XRechnung e-invoices
---
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rechnung2X: German PDF invoices to XRechnung</title>
<style>
body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;color:#1f2933;background:#f5f7fa;line-height:1.5}
header{background:#1e3a5f;color:#fff;padding:32px 24px}
header h1{margin:0 0 6px;font-size:28px}
header p{margin:0;max-width:820px;color:#d6e2f0}
main{max-width:1100px;margin:0 auto;padding:24px}
.pipeline{background:#fff;border-radius:8px;padding:14px 18px;margin-bottom:24px;font-size:14px}
.card{background:#fff;border-radius:8px;padding:20px;margin-bottom:24px;display:grid;grid-template-columns:340px 1fr;gap:24px}
.card img{width:100%;border:1px solid #dde3ea;border-radius:4px}
.badge{display:inline-block;padding:3px 10px;border-radius:12px;font-weight:600;font-size:13px}
.ok{background:#e5f4e4;color:#1d6b2a}.bad{background:#fbebeb;color:#9b1c1c}
.score{font-size:22px;font-weight:700;margin:10px 0 4px}
table{border-collapse:collapse;font-size:13px;width:100%;margin-top:8px}
td,th{border-bottom:1px solid #e6eaef;padding:4px 6px;text-align:left;vertical-align:top}
details{margin-top:10px}summary{cursor:pointer;font-weight:600}
pre{background:#0f1720;color:#e6edf3;padding:12px;border-radius:6px;overflow:auto;max-height:420px;font-size:12px}
.note{font-size:13px;color:#52606d}
footer{text-align:center;padding:24px;font-size:13px;color:#52606d}
@media(max-width:800px){.card{grid-template-columns:1fr}}
</style></head><body>
<header>
  <h1>Rechnung2X</h1>
  <p>German PDF invoices converted to EN 16931 / XRechnung e-invoices with an LLM,
  each result checked by the official KoSIT validator and compared field by field
  with the known correct values.</p>
</header>
<main>
  <div class="pipeline"><b>Pipeline:</b> PDF → text ({{ text_method }}) → {{ model }} →
  normalisation → schema &amp; arithmetic checks → XRechnung 3.0 (UBL) → KoSIT validator 1.6.3.
  <br><span class="note">Results below are real outputs of the pipeline on three synthetic
  invoices (fake companies and data), one per layout. Not a compliance product.</span></div>

  {% for c in cards %}
  <section class="card">
    <div><img src="{{ c.layout }}.png" alt="{{ c.layout }} invoice">
      <p class="note">Layout: <b>{{ c.layout }}</b></p></div>
    <div>
      {% if c.stage == "accepted" %}<span class="badge ok">Valid XRechnung (KoSIT: accepted)</span>
      {% else %}<span class="badge bad">{{ c.stage }}</span>{% endif %}
      <div class="score">{{ c.correct }}/{{ c.total }} fields correct</div>
      <span class="note">LLM time {{ c.latency }} s · "valid" checks the format and rules,
      field accuracy checks the values</span>
      {% if c.wrong %}
      <table><tr><th>Field</th><th>Correct value</th><th>Extracted</th></tr>
      {% for f, t, p in c.wrong %}<tr><td>{{ f }}</td><td>{{ t }}</td><td>{{ p }}</td></tr>{% endfor %}
      </table>{% endif %}
      {% if c.errors %}<details open><summary>Errors</summary><ul>
      {% for e in c.errors %}<li>{{ e }}</li>{% endfor %}</ul></details>{% endif %}
      <details><summary>Extracted fields (JSON)</summary><pre>{{ c.json }}</pre></details>
      {% if c.xml %}<details><summary>XRechnung XML</summary><pre>{{ c.xml }}</pre>
      <a href="{{ c.layout }}.xml" download>Download XML</a></details>{% endif %}
    </div>
  </section>
  {% endfor %}
</main>
<footer>Code, tests and evaluation: <a href="{{ github }}">{{ github }}</a></footer>
</body></html>"""


if __name__ == "__main__":
    main()