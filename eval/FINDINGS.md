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
## Repair loop (step 5)

Rule, fixed before measuring: an invoice that fails validation (no JSON, schema,
KoSIT) gets ONE second attempt. Feedback = its previous JSON + the validator messages,
plus the instruction to copy printed values and not change a value only to pass a check.
Ground truth is never used. Repair prompt v1, developed on dev only, then frozen.

Outcomes of a repair that KoSIT accepts:
- fixed: every scored field correct
- pre-existing: wrong, but only in fields that were already wrong in attempt 1
  (errors no validator can see; the repair did not cause them)
- introduced: the repair made a correct field wrong (fudging to pass a check)

| split | model | failed | fixed | pre-existing | introduced | still failing |
|---|---|---|---|---|---|---|
| dev | 20b | 8 | 1 | 0 | 0 | 7 |
| dev | 120b | 2 | 1 | 0 | 0 | 1 |
| test_seen | 20b | 19 | 3 | 3 | 0 | 13 |
| test_seen | 120b | 6 | 2 | 1 | 0 | 3 |
| test_heldout | 20b | 19 | 0 | 5 | 0 | 14 |
| test_heldout | 120b | 6 | 1 | 1 | 0 | 4 |

Across both test splits, repair got 16 of 50 failed invoices accepted by KoSIT; only 6
were correct. The other 10 carried errors from attempt 1 in fields no validator checks
(e-mail addresses, buyer VAT ID, names, addresses, payment terms). Repair never made a
correct field wrong, but on held-out layouts it fixed 1 of 25 invoices and moved 6 from
human review to silent errors. On its own, repair converts caught errors into silent
ones; it is only safe together with the agreement check.

What the repairs did on dev (scripts/repair_diff.py):
- Ignored the feedback: 2 of 8 20b repairs returned exactly the same answer.
- Real fix: dev_0013, a dropped IBAN digit restored (but a new VAT error introduced).
- Fudging, observed once: dev_0011 was rejected for BR-E-09; the model changed five
  printed 7% VAT rates to 0% and the tax amount to 0 to satisfy the rule, despite the
  instruction. Caught by a schema check. Did not occur on test_seen.

Next step (not done): translate KoSIT BT codes into JSON field names in the feedback.

### dev (20 invoices per model)
| model | failed | fixed | hidden | still failing |
|---|---|---|---|---|
| gpt-oss-20b | 8 | 1 | 0 | 7 |
| gpt-oss-120b | 2 | 1 | 0 | 1 |

What the repairs did (scripts/repair_diff.py):
- Ignored the feedback: 2 of 8 20b repairs returned exactly the same answer.
- Real fix: dev_0013, a dropped IBAN digit restored (but a new VAT error introduced).
- Fudging: dev_0011 was rejected for BR-E-09; the model changed five printed 7% VAT
  rates to 0% and the tax amount to 0 to satisfy the rule, despite the instruction.
  Caught only because a schema check failed. Hidden = 0 on dev is luck, not safety:
  the mechanism by which repair turns a caught error into a silent one is real.

Next step (not done): translate KoSIT BT codes into JSON field names in the feedback.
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