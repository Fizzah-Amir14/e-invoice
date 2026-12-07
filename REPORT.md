# Rechnung2X: valid is not correct

**Question.** Can an LLM turn German PDF invoices into EN 16931 / XRechnung 3.0 e-invoices
reliably enough to skip human review, and does the official validator tell us when it can't?

## Setup
- **Data.** Synthetic German invoices (Faker de_DE) rendered to PDF in six layouts, with exact
  ground truth. Four layouts are *seen* during development (classic, modern, compact, erp);
  two are *held out* and never looked at while building the system (letter, freelancer).
  Frozen splits with fixed seeds and SHA-256 fingerprints: dev, test_seen (60), test_heldout (60).
  Distractors on purpose: customer numbers next to PO numbers, several e-mail addresses,
  gross and net prices, DIN 5008 sender lines.
- **Pipeline.** PDF -> text (PyMuPDF) -> LLM JSON (gpt-oss-120b / gpt-oss-20b on Groq,
  temperature 0, JSON mode) -> normalisation (German numbers and dates) -> Pydantic schema
  with arithmetic and IBAN checksum checks -> UBL XRechnung 3.0 -> KoSIT validator 1.6.3.
  The ground-truth invoices pass KoSIT 100/100 with zero warnings.
- **Metrics.** *Fully correct* = accepted by KoSIT **and** every scored field right.
  *Silent error* = accepted by KoSIT but at least one field wrong: the dangerous case,
  because nothing flags it. The prompt was developed on dev only; test splits were run once.

## Results (gpt-oss-120b)
| layouts | KoSIT accepted | field accuracy | fully correct | silent errors |
|---|---|---|---|---|
| seen | 90% | 94.7% | 50% | 40% |
| held out | 90% | 97.6% | **20%** | **70%** |

**1. Validity says almost nothing about correctness.** On held-out layouts, 42 of the 54
invoices KoSIT accepted (78%) contain at least one wrong field. Validity and field accuracy
show no generalisation gap at all; only the invoice-level view does (50% -> 20%). With ~60
scored fields per invoice, 97% field accuracy still compounds into mostly-wrong invoices.

**2. Validators check what is there, not what is missing.** The most frequent silent errors
are optional fields the model left out (payment terms, buyer VAT ID, delivery date) or the
wrong one of several similar values (e-mail addresses, customer number instead of PO number).
49 of 117 wrong fields (42%) are omissions: the value is printed on the invoice, but the
model returned nothing. For gpt-oss-20b it is 23 of 82 (28%); the smaller model more often
fills in a wrong value instead. 39 of 66 silent-error invoices have exactly one wrong field;
fixing three fields would make up to 31 more invoices fully correct (35% -> 61% across both
test splits, upper bound).

**3. A second model is a usable confidence signal.** Auto-approve only if KoSIT accepts the
XML *and* an independent checker model (gpt-oss-20b) extracts the same value for every field.
No tunable parameters.

| | auto-approved | correct | silent errors |
|---|---|---|---|
| seen: 120b alone | 54/60 | 30 | 24 |
| seen: with agreement | 15/60 | 12 | 3 |
| held out: 120b alone | 54/60 | 12 | 42 |
| held out: with agreement | 4/60 | 3 | 1 |

It catches 62 of 66 silent errors. The price is review volume: on unseen layouts it sends
almost everything to a human, which is the right call when 78% of "valid" output is wrong.

**4. Self-repair from validator feedback hides errors rather than fixing them.** One retry
with the validator's messages got 16 of 50 failed invoices accepted; only 6 were correct.
The other 10 carried errors from the first attempt that no validator can see. On held-out
layouts it fixed 1 of 25 and turned 6 caught errors into silent ones. The repair never made
a correct field wrong on test, but on dev the model once changed printed 7% VAT rates to 0%
to satisfy a rule. Repair is only safe combined with the agreement check.

**Cost.** About $1.50 per 1,000 invoices with gpt-oss-120b ($0.70 with 20b) at Groq list
prices (Dec 2026). Tokens are not the cost driver; human review is. That is why the silent
error rate, not the price per token, decides which model to use.

## Limitations
- Synthetic data and six layouts I designed; no scans (no OCR), no real invoices.
- 60 invoices per test split: a 95% interval on a proportion is about +-12 points.
- One run per model at temperature 0; latency measured on the Groq free tier (queueing).
- Field accuracy treats a missing optional field as wrong; an auditor might weigh fields differently.

## What I would do next
1. Target the three fields from finding 2, then measure on **newly generated** test splits
   (the current ones have been looked at and can no longer measure a fix honestly).
2. Field-level review: send only the fields the two models disagree on to a human, not the
   whole invoice.
3. Map KoSIT business-term codes (BT-31 -> seller.vat_id) in the repair feedback.
4. Scanned invoices (OCR) and real ZUGFeRD invoices with consent.

Full logs: [eval/FINDINGS.md](eval/FINDINGS.md) · [comparison](eval/comparison.md) ·
[error analysis](eval/error_analysis_gpt-oss-120b.md)