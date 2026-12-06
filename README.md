# Rechnung2X
[![tests](https://github.com/Fizzah-Amir14/e-invoice/actions/workflows/tests.yml/badge.svg)](https://github.com/Fizzah-Amir14/e-invoice/actions/workflows/tests.yml)

German PDF invoice -> **EN 16931 / XRechnung 3.0** UBL e-invoice with an LLM, validated by the
official **KoSIT** validator, and an evaluation that asks the question validators can't answer:
*is the accepted invoice actually correct?*

**Showcase:** [huggingface.co/spaces/fizzahamir-14/rechnung2x](https://huggingface.co/spaces/fizzahamir-14/rechnung2x)
· **Write-up:** [REPORT.md](REPORT.md)

## Key results (gpt-oss-120b, 60 invoices per split)
| layouts | KoSIT accepted | field accuracy | fully correct | silent errors |
|---|---|---|---|---|
| seen during development | 90% | 94.7% | 50% | 40% |
| held out | 90% | 97.6% | 20% | 70% |

- **Valid is not correct:** on unseen layouts, 78% of the invoices KoSIT accepts contain a wrong field.
- **Two-model agreement** as an auto-approval gate catches 62 of 66 silent errors.
- **Repair** with validator feedback rescues 9 of 25 failed invoices and never introduced an error on test.
- **Cost:** about $1.50 per 1,000 invoices; human review, not tokens, is the real cost.

Full comparison of both models: [eval/comparison.md](eval/comparison.md).

## How it works
```text
PDF -> text (PyMuPDF) -> LLM JSON (Groq, gpt-oss) -> normalise (German numbers, dates)
    -> Pydantic schema (arithmetic + IBAN checks) -> UBL XRechnung 3.0 -> KoSIT validator
    -> [optional] repair: one retry with the validator's messages
    -> [optional] agreement: auto-approve only if a second model extracts the same fields
```

## Evaluation design
- Synthetic invoices with exact ground truth, six layouts; **letter** and **freelancer** are held
  out and were never seen during development. Frozen splits (seeds + SHA-256 fingerprints).
- Prompt and normaliser developed on **dev only**; test splits run once.
- **Fully correct** = KoSIT accepts it and every scored field is right.
  **Silent error** = KoSIT accepts it but at least one field is wrong.
- Scoring rules: lists compared order-independently; names, streets, cities and payment terms
  case- and whitespace-insensitive; phone numbers by digits; constant fields (type code,
  currency, payment means, VAT category, country code) not scored.
- The only change made after looking at test results was a bug fix in the agreement check,
  documented with both versions in [eval/FINDINGS.md](eval/FINDINGS.md).

## Quick start
Requires Python 3.13, Java 17 and the KoSIT validator 1.6.3 with the XRechnung configuration
unpacked into `validator/` (not in the repo).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium        # or set BROWSER_CHANNEL=msedge
copy .env.example .env                       # then add your GROQ_API_KEY to .env
python -m pytest -q
```

Run and evaluate:
```powershell
python -m src.pipeline --model openai/gpt-oss-120b --split test_seen --text pymupdf --limit 60
python -m src.evaluate --model openai/gpt-oss-120b --split test_seen --text pymupdf
python -m src.agreement --split test_seen
python -m scripts.compare_table
python -m scripts.error_analysis --model openai/gpt-oss-120b
```

REST API:
```powershell
python -m uvicorn src.api:app --port 8000      # docs at http://localhost:8000/docs
```

## Repository
| path | what |
|---|---|
| `src/generate.py`, `src/templates/`, `src/render.py`, `src/splits.py` | synthetic invoices, six layouts, frozen splits |
| `src/extract.py`, `src/normalize.py`, `src/schema.py` | LLM extraction, normalisation, validated schema |
| `src/ubl.py`, `src/kosit.py` | XRechnung UBL generation, KoSIT validation (CLI or daemon) |
| `src/pipeline.py`, `src/service.py`, `src/api.py` | end-to-end pipeline with repair, service, REST API |
| `src/metrics.py`, `src/evaluate.py`, `src/agreement.py`, `src/repair_report.py` | evaluation |
| `scripts/` | comparison table, error analysis, diagnostics |
| `eval/` | findings log, comparison, error analysis |

Tests run in CI on every push; tests that need the KoSIT validator are skipped there.

## Limitations
Synthetic data only, six layouts, no scans, 60 invoices per test split. Details and next steps
in [REPORT.md](REPORT.md).

**Do not upload real invoices with personal data to the demo.**