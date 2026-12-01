---
title: Rechnung2X
emoji: 🧾
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 7860
short_description: German PDF invoices to validated XRechnung e-invoices
---

# Rechnung2X

Converts German PDF invoices into EN 16931 / XRechnung e-invoices with an LLM,
and checks every result with the official KoSIT validator.

- Extraction: gpt-oss-120b (via Groq) on PDF text extracted with PyMuPDF
- Output: XRechnung 3.0 (UBL), validated by KoSIT validator 1.6.3
- Examples are synthetic invoices with fake data

A technical prototype, not a compliance product. Do not upload real invoices
containing personal or confidential data.

Code and evaluation: https://github.com/Fizzah-Amir14/e-invoice