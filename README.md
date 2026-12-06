# Rechnung2X
[![tests](https://github.com/Fizzah-Amir14/e-invoice/actions/workflows/tests.yml/badge.svg)](https://github.com/Fizzah-Amir14/e-invoice/actions/workflows/tests.yml)
**German PDF invoices → validated XRechnung e-invoices, with an honest evaluation.**

Rechnung2X reads a German PDF invoice, extracts the legally required fields with an LLM,
maps them to the EN 16931 / XRechnung 3.0 format, and checks every result with the
official KoSIT validator. Every extraction is also compared field by field against the
known correct values, because "valid XML" and "correct values" are not the same thing.

**Live showcase:** https://huggingface.co/spaces/fizzahamir-14/rechnung2x

> Status: first version (December 2026). Numbers below are early results on small samples
> and are labelled as such. A technical prototype, not a compliance product.

---

## Why this problem

Germany is phasing out PDF invoices for domestic B2B trade:

| Date | What changes |
|---|---|
| 1 Jan 2025 | Every domestic B2B company must be able to **receive** e-invoices |
| 1 Jan 2027 | Companies with prior-year turnover above EUR 800,000 must **issue** e-invoices |
| 1 Jan 2028 | All domestic B2B companies must issue e-invoices |

A PDF does not count as an e-invoice. Valid formats are structured data based on EN 16931,
such as XRechnung (XML). Suppliers, freelancers and older systems still produce PDFs,
so someone has to turn them into compliant structured data.

## How it works

```
PDF ─► text extraction (PyMuPDF) ─► LLM (gpt-oss-120b via Groq, JSON output)
    ─► normalisation (German number and date formats)
    ─► schema + arithmetic checks (Pydantic: totals, VAT, IBAN checksum)
    ─► XRechnung 3.0 UBL XML (lxml)
    ─► official KoSIT validator 1.6.3 (accepted / rejected + rule IDs)
```

An invoice that fails the checks is flagged for human review instead of being passed off as valid.

## Results so far

### 1. The XML mapping is correct
XML built from the **known correct values** of 100 synthetic invoices:
**100/100 accepted** by the KoSIT validator. So any later rejection points at the
extraction, not at the mapping.

### 2. Text extraction mattered as much as the model
First run, 10 invoices across 3 layouts, share of invoices accepted by KoSIT:

| Model | pdfplumber | PyMuPDF |
|---|---|---|
| gpt-oss-120b | 6/10 (sidebar layout 0/3) | **10/10** (sidebar layout 3/3) |
| gpt-oss-20b | 4/10 | 5/10 |

The cause was found by reading what the model actually received. On the layout with a
sidebar, line-by-line extraction interleaved the sidebar with the main column: the buyer's
post code landed between "Referenz" and the order number, and the contact phone number sat
between two table rows. The model then returned the post code as the buyer reference.
Block-based extraction kept the columns apart and fixed it for the large model.
The small model barely changed, which suggests its errors come from the model itself.

*10 invoices per cell: a direction, not a final result. The full evaluation on held-out
layouts is in progress.*

### 3. "Valid" is not "correct"
Field-level accuracy on the three showcase invoices (gpt-oss-120b, PyMuPDF):

| Layout | KoSIT | Fields correct |
|---|---|---|
| classic | accepted | 49/51 |
| modern (sidebar) | accepted | 78/79 |
| compact | accepted | 63/63 |

All three are legally valid XRechnung, but only one is fully correct. The recurring error:
the model confuses the **seller's electronic address** with the **contact person's email**,
in both directions. The validator cannot catch this, because both are well-formed email
addresses. That is why this project measures field accuracy separately.

### Lessons from building the evaluation
- **An output cap silently broke a reasoning model.** gpt-oss-20b first scored 0/3: its
  answers were cut off at 2,048 tokens. Fixed before comparing models.
- **The metric had a bug.** Comparing lists by position counted a correctly extracted VAT
  breakdown, listed in a different order, as 6 errors. Lists are now compared by meaning
  (VAT rate, line number), with tests that real errors are still counted.

## Run it locally

Requirements: Python 3.11+, Java 17+ (for the validator), Microsoft Edge or Chromium (for PDF rendering).

```bash
git clone https://github.com/Fizzah-Amir14/e-invoice.git
cd e-invoice
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

**API keys:** copy `.env.example` to `.env` and add a free Groq key (`GROQ_API_KEY`).

**Validator:** download `validator-1.6.3-standalone.jar` from
[itplr-kosit/validator](https://github.com/itplr-kosit/validator/releases) and the
XRechnung configuration from
[itplr-kosit/validator-configuration-xrechnung](https://github.com/itplr-kosit/validator-configuration-xrechnung/releases)
into `validator/` and `validator/config/`.

```bash
python -m src.generate --n 100 --seed 42      # synthetic invoices with known correct values
python -m src.render                          # render them to PDF in 3 layouts
python -m src.build_xml --limit 100           # build XML from the correct values, validate
python -m src.pipeline --model openai/gpt-oss-120b --limit 10 --text pymupdf
python app.py                                 # local demo at http://127.0.0.1:7860
python -m pytest tests/                       # 39 tests
```

For fast validation in the demo, start the validator once as a daemon:
`java -jar validator/validator-1.6.3-standalone.jar -s validator/config/scenarios.xml -r validator/config -D -P 8081 --disable-gui`
and set `KOSIT_URL=http://localhost:8081` in `.env`.

## Project structure

```
src/
  schema.py      Pydantic model of the supported EN 16931 fields, with arithmetic checks
  generate.py    synthetic German invoices (Faker de_DE, 19%/7% VAT, Skonto)
  render.py      3 HTML layouts -> PDF
  dataset.py     (PDF text, correct values) pairs; pdfplumber or PyMuPDF
  extract.py     LLM extraction with a versioned cache
  normalize.py   German number and date formats
  ubl.py         XRechnung 3.0 UBL builder
  kosit.py       KoSIT validator: command line and daemon mode
  pipeline.py    end-to-end run with a stage funnel
  metrics.py     field-level comparison against the correct values
  service.py     one PDF end to end (demo, later the API)
tests/           unit and end-to-end tests
```

## Scope and limitations

- **Synthetic data.** Invoices are generated, so the correct values are exact. Real invoices
  are messier; scanned copies and public sample files are planned to test this.
- **Small samples so far.** Results on 10 invoices are a direction, not a verdict.
- **v1 scope:** German-language B2B invoices in EUR; no credit notes, cross-border invoices
  or Peppol sending.
- **Strict matching.** Free-text fields such as payment terms are compared exactly for now.
- **Not legal or tax advice.** A technical prototype.

## Next steps

- Full test set (~400 invoices: 6–8 layouts, scanned copies, public ZUGFeRD samples)
  with **held-out layouts**, so the model is tested on layouts it has never seen
- A repair loop that feeds validator errors back to the LLM, measured before and after
- Model comparison on accuracy, cost per invoice and latency
- FastAPI service in Docker, with the evaluation running in CI
