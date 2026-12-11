# Rechnung2X
[![tests](https://github.com/Fizzah-Amir14/e-invoice/actions/workflows/tests.yml/badge.svg)](https://github.com/Fizzah-Amir14/e-invoice/actions/workflows/tests.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-blue)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![Docker](https://img.shields.io/badge/run-Docker-2496ED)
![XRechnung 3.0](https://img.shields.io/badge/XRechnung-3.0-lightgrey)

German PDF invoice -> **EN 16931 / XRechnung 3.0** UBL e-invoice with an LLM, validated by the
official **KoSIT** validator, and an evaluation that asks the question validators can't answer:
*is the accepted invoice actually correct?*

**Showcase:** [huggingface.co/spaces/fizzahamir-14/rechnung2x](https://huggingface.co/spaces/fizzahamir-14/rechnung2x)
· **Write-up:** [REPORT.md](REPORT.md)
· **Run it:** `docker compose up api` ([details](#run-with-docker))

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
```mermaid
flowchart LR
    A[PDF invoice] --> B[Text<br/>PyMuPDF]
    B --> C[LLM JSON<br/>Groq gpt-oss]
    C --> D[Normalise<br/>German numbers, dates]
    D --> E{Pydantic schema<br/>arithmetic + IBAN}
    E -->|valid| F[UBL XRechnung 3.0]
    E -->|invalid| R[Human review]
    F --> G{KoSIT validator}
    G -->|rejected| H[Repair: one retry<br/>with validator messages]
    H --> C
    G -->|accepted| I{Agreement:<br/>second model matches?}
    I -->|yes| J[Auto-approve]
    I -->|no| R
```
Repair and agreement are optional stages; the evaluation reports results with and without them.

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
Requires Python 3.13, Java 17+ and the KoSIT validator 1.6.3 with the XRechnung configuration
in `validator/` (not in the repo): `bash scripts/fetch_validator.sh` downloads both. Or skip all
of this and [run with Docker](#run-with-docker).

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

## Run with Docker
The image bundles Python, Java and the official KoSIT validator (downloaded and
checksum-verified at build time), so nothing else needs installing.

```bash
cp .env.example .env              # add your GROQ_API_KEY
docker compose up --build api     # REST API: http://localhost:8000/docs
docker compose --profile demo up demo   # Gradio demo: http://localhost:7860
```

```bash
curl http://localhost:8000/health
# {"status":"ok","validator":true,"llm_configured":true}

curl -F "file=@demo/samples/classic.pdf" http://localhost:8000/convert.xml -o xrechnung.xml
```

| endpoint | returns |
|---|---|
| `GET /health` | app status, KoSIT daemon status, whether an LLM key is set |
| `POST /convert` | stage, extracted fields, validator errors/warnings, XML |
| `POST /convert.xml` | XRechnung XML only; `422` if KoSIT rejects it |

One image serves both: `APP_MODE=api` or `APP_MODE=demo` (the Hugging Face Space uses the demo).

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

CI runs on every push: the full test suite against a live KoSIT validator daemon, plus a
Docker build with a smoke test of the running API container.

## Limitations
Synthetic data only, six layouts, no scans, 60 invoices per test split. Details and next steps
in [REPORT.md](REPORT.md).

**Do not upload real invoices with personal data to the demo.**