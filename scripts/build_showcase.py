"""Build a static showcase page from real pipeline results.

Samples: the FIRST dev-split invoice of each seen layout (not selected by result).
PDF and ground truth come from the same frozen split, so they cannot drift apart.

Usage:  python -m scripts.build_showcase      (then open showcase/index.html)
"""
import json
from pathlib import Path

import pymupdf
from dotenv import load_dotenv
from jinja2 import Environment

from src.dataset import load_examples
from src.extract import extract
from src.metrics import compare
from src.normalize import normalize
from src.pipeline import check, run_kosit
from src.service import DEFAULT_MODEL, DEFAULT_TEXT_METHOD

load_dotenv()

OUT = Path("showcase")
SPLIT = "dev"
LAYOUTS = ["classic", "modern", "compact", "erp"]
GITHUB = "https://github.com/Fizzah-Amir14/e-invoice"


def first_page_png(pdf: Path, png: Path) -> None:
    with pymupdf.open(pdf) as doc:
        doc[0].get_pixmap(dpi=110).save(png)


def find_pdf(invoice_id: str) -> Path:
    pdf = next((Path("data") / SPLIT).rglob(f"{invoice_id}.pdf"), None)
    if pdf is None:
        raise FileNotFoundError(f"{invoice_id}.pdf not found under data/{SPLIT}")
    return pdf


def main() -> None:
    OUT.mkdir(exist_ok=True)
    examples = load_examples(Path("data") / SPLIT, method=DEFAULT_TEXT_METHOD)
    cards = []
    for layout in LAYOUTS:
        ex = next(e for e in examples if e.layout == layout)      # first one, not cherry-picked
        pdf = find_pdf(ex.id)
        r = extract(ex, DEFAULT_MODEL)              # cached by the dev run: no API call
        outcome = check(r, OUT / f"{layout}.xml")   # schema + arithmetic -> XML
        run_kosit({ex.id: outcome}, Path("data/runs/showcase_reports"))
        data = normalize(r.data) if r.data else {}
        truth = ex.truth.model_dump(mode="json")
        correct, total, wrong = compare(truth, data)
        xml = outcome.xml.read_bytes() if outcome.xml and outcome.xml.exists() else b""

        first_page_png(pdf, OUT / f"{layout}.png")
        cards.append({
            "layout": layout, "id": ex.id, "stage": outcome.stage, "latency": r.latency_s,
            "correct": correct, "total": total, "wrong": wrong,
            "errors": outcome.errors, "warnings": [],
            "json": json.dumps(data, indent=2, ensure_ascii=False, default=str),
            "xml": xml.decode("utf-8") if xml else "",
        })
        print(f"{layout} ({ex.id}): {outcome.stage}, {correct}/{total} fields correct")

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
.box{background:#fff;border-radius:8px;padding:14px 18px;margin-bottom:24px;font-size:14px}
.box h2{font-size:18px;margin:0 0 8px}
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
  <p>German PDF invoices converted to EN 16931 / XRechnung 3.0 e-invoices with an LLM,
  checked by the official KoSIT validator, and compared field by field with the known
  correct values. Main finding: <b>valid is not correct</b>.</p>
</header>
<main>
  <div class="box"><h2>Evaluation ({{ model }}, 60 test invoices per row)</h2>
  <table>
    <tr><th>layouts</th><th>KoSIT accepted</th><th>field accuracy</th><th>fully correct</th><th>silent errors</th></tr>
    <tr><td>seen during development</td><td>90%</td><td>94.7%</td><td>50%</td><td>40%</td></tr>
    <tr><td>held out (never seen)</td><td>90%</td><td>97.6%</td><td><b>20%</b></td><td><b>70%</b></td></tr>
  </table>
  <p class="note">Silent error = accepted by the validator, but at least one field wrong.
  On unseen layouts, 78% of the invoices KoSIT accepts contain a wrong field. A second model
  as a checker catches 62 of 66 silent errors.
  <a href="{{ github }}/blob/main/REPORT.md">Read the one-page report</a>.</p></div>

  <div class="box"><b>Pipeline:</b> PDF → text ({{ text_method }}) → {{ model }} →
  normalisation → schema &amp; arithmetic checks → XRechnung 3.0 (UBL) → KoSIT validator 1.6.3.
  <br><span class="note">The examples below are the first invoice of each layout in the
  development split, not selected by result. Synthetic data: fake companies and people.
  Not a compliance product.</span></div>

  {% for c in cards %}
  <section class="card">
    <div><img src="{{ c.layout }}.png" alt="{{ c.layout }} invoice">
      <p class="note">Layout: <b>{{ c.layout }}</b> · {{ c.id }}</p></div>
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