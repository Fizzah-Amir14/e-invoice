# Model comparison

| layouts | model | n | KoSIT accepted | fully correct | silent errors | field accuracy | line F1 | tokens in / out | USD per 1,000 invoices | latency p50 / p95 (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| seen | gpt-oss-120b | 60 | 90% | 50% | 40% | 94.7% | 0.957 | 1,912 / 1,286 | 1.54 | 14.9 / 38.6 |
| seen | gpt-oss-20b | 60 | 68% | 33% | 35% | 97.9% | 0.932 | 1,912 / 971 | 0.67 | 17.8 / 37.5 |
| heldout | gpt-oss-120b | 60 | 90% | 20% | 70% | 97.6% | 0.993 | 1,977 / 1,273 | 1.56 | 11.6 / 36.6 |
| heldout | gpt-oss-20b | 60 | 68% | 13% | 55% | 97.1% | 0.971 | 1,977 / 994 | 0.69 | 15.1 / 32.6 |

Silent errors = accepted by KoSIT but at least one field wrong. Prices: Groq on-demand list prices (Dec 2026); gpt-oss-120b $0.33/$0.71 per 1M tokens in/out, gpt-oss-20b $0.17/$0.36 per 1M tokens in/out. Latency measured on the Groq free tier, including rate-limit queueing.
