# Findings log

Running record of results, in the order they were produced. Test splits were never
used for tuning; the only change made after looking at test is agreement v1 -> v2
(a field-selection bug, documented below).

## Seen vs held-out layouts (gpt-oss-120b, pymupdf, prompt v4)
| | test_seen | test_heldout |
|---|---|---|
| KoSIT accepted | 0.90 | 0.90 |
| fully automated | 0.48 | 0.20 |
| silent errors | 0.40 | 0.70 |
| field accuracy | 0.947 | 0.976 |

Standard metrics (validity, field accuracy) show no generalisation gap; invoice-level
correctness drops from 48% to 20%. gpt-oss-20b on test_heldout: KoSIT 0.683,
automated 0.133, silent 0.55, field accuracy 0.971.

## Agreement check (primary gpt-oss-120b, checker gpt-oss-20b, pymupdf, prompt v4)

Rule, fixed before measuring: auto-approve only if KoSIT accepts the primary's XML
AND both models extract the same value for every scored schema field.

### test_seen (60 invoices)
| | auto-approved | correct | silent errors | silent rate among auto |
|---|---|---|---|---|
| 120b alone | 54/60 | 30 | 24 | 44% |
| agreement v1 | 14/60 | 12 | 2 | 14% |
| agreement v2 | 15/60 | 12 | 3 | 20% |

v2: 21 of 24 silent errors caught; 18 correct invoices sent to review.

### test_heldout (60 invoices)
| | auto-approved | correct | silent errors |
|---|---|---|---|
| 120b alone | 54/60 | 12 | 42 |
| agreement v2 | 4/60 | 3 | 1 |

v2: 41 of 42 silent errors caught; 9 correct invoices sent to review.
On unseen layouts the models disagree on 56 of 60 invoices: the signal detects the
distribution shift and stops trusting the output. (v1, measured on 47/60 before the
run was complete: 1/47 auto-approved.)

### Bug: agreement v1 -> v2
v1 compared every field either model produced, including fields outside the schema
(e.g. buyer.contact.*), which pydantic drops and the evaluation never scores. This sent
invoices to review for no reason. v2 compares only schema fields; a test checks that
every ground-truth field is still compared. v2 lets one more silent error through on
test_seen: v1 caught it only because of a spurious disagreement on an invented field.

## Error patterns seen in disagreements (for the error analysis)
- Gross vs net: one model reads unit prices incl. VAT (x1.19), e.g. 1332.77 vs 1586.05.
- Dropped lines: 120b omitted ~24 lines on a long invoice (ts_0041).
- IBAN digit transposition (...0828... vs ...0882...); the checksum validator catches it.
- Wrong field: an email address as buyer.name; DIN 5008 sender line copied into street.
- Invented values: 20b returns "N/A" for missing phone/email.
- 20b puts the company name in seller.contact.name (erp layout, label "Sachbearbeiter").
- Letter layout: models pick different emails for seller.electronic_address
  (38 of 60 held-out invoices disagree on it).
- 20b on letter: 9 invalid IBAN checksums (all caught by validation, none silent).
- C62 vs H87: the PDFs distinguish them ("Einh." vs "Stk." in 42/60 test_seen PDFs),
  so unit_code disagreements are real model errors, not a ground-truth ambiguity.

## Headline
Valid XML is not a correct invoice: on held-out layouts, 42 of the 54 invoices KoSIT
accepted (78%) contained at least one wrong field, despite 97.6% field accuracy.
A second model as checker catches 41 of those 42, at the cost of sending almost every
held-out invoice to human review.