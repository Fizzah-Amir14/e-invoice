# Error analysis: openai/gpt-oss-120b, test_seen + test_heldout

66 of 120 invoices are silent errors (accepted by KoSIT, at least one field wrong).

| field | silent invoices with it wrong | share | omitted (None) | classic | compact | erp | freelancer | letter | modern | fully correct if only this field were fixed |
|---|---|---|---|---|---|---|---|---|---|---|
| payment_terms | 23 | 35% | 17 | 2 | 6 | 1 | 6 | 7 | 1 | 13 |
| buyer.vat_id | 16 | 24% | 15 | 0 | 0 | 0 | 3 | 13 | 0 | 9 |
| seller.electronic_address | 14 | 21% | 0 | 0 | 1 | 0 | 3 | 10 | 0 | 3 |
| delivery_date | 14 | 21% | 14 | 0 | 0 | 0 | 9 | 5 | 0 | 9 |
| seller.contact.email | 10 | 15% | 0 | 2 | 2 | 6 | 0 | 0 | 0 | 1 |
| seller.contact.name | 7 | 11% | 0 | 0 | 1 | 6 | 0 | 0 | 0 | 0 |
| buyer_reference | 5 | 8% | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 3 |
| buyer.electronic_address | 5 | 8% | 0 | 1 | 0 | 0 | 0 | 4 | 0 | 0 |
| buyer.name | 4 | 6% | 0 | 0 | 1 | 0 | 0 | 3 | 0 | 0 |
| buyer.address.street | 3 | 5% | 1 | 0 | 1 | 0 | 0 | 2 | 0 | 0 |
| buyer.address.city | 3 | 5% | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| buyer.address.post_code | 2 | 3% | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| seller.vat_id | 2 | 3% | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| due_date | 2 | 3% | 2 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| seller.contact.phone | 1 | 2% | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |

39 of 66 silent-error invoices have exactly one wrong field.
49 of 117 wrong fields are omissions (the model returned None for a value printed on the invoice).
Fixing only payment_terms, buyer.vat_id, delivery_date would make 31 more invoices fully correct (upper bound; single-error invoices only).

## Examples (expected -> extracted)

| field | invoice | layout | expected | extracted |
|---|---|---|---|---|
| payment_terms | ts_0007 | compact | `'2% Skonto bei Zahlung bis 01.03.2026, net...` | `None` |
| buyer.vat_id | th_0003 | letter | `'DE152846848'` | `None` |
| seller.electronic_address | ts_0051 | compact | `'annekatrin94@karge.net'` | `'haeringmariusz@example.com'` |
| delivery_date | th_0005 | letter | `'2026-04-02'` | `None` |
| seller.contact.email | ts_0007 | compact | `'schusterjeannine@example.org'` | `'harryheydrich@weinhage.com'` |
| seller.contact.name | ts_0008 | erp | `'Franz Klemt'` | `'Putz Junitz AG & Co. KGaA'` |
| buyer_reference | ts_0012 | erp | `'PO-524184'` | `'074883'` |
| buyer.electronic_address | ts_0013 | classic | `'okallert@kraushaar.net'` | `'florian09@example.org'` |
| buyer.name | ts_0011 | compact | `'Fliegner'` | `'Fliegner, Eugenie'` |
| buyer.address.street | ts_0011 | compact | `'Eugenie-Stiffel-Weg 6885'` | `'Stifel-Weg 6885'` |
