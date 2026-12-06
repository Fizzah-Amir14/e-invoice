# Error analysis: openai/gpt-oss-20b, test_seen + test_heldout

54 of 120 invoices are silent errors (accepted by KoSIT, at least one field wrong).

| field | silent invoices with it wrong | share | omitted (None) | classic | compact | erp | freelancer | letter | fully correct if only this field were fixed |
|---|---|---|---|---|---|---|---|---|---|
| seller.electronic_address | 20 | 37% | 0 | 0 | 0 | 0 | 16 | 4 | 8 |
| payment_terms | 17 | 31% | 16 | 2 | 3 | 0 | 8 | 4 | 8 |
| seller.contact.name | 13 | 24% | 0 | 0 | 0 | 10 | 0 | 3 | 7 |
| seller.contact.email | 9 | 17% | 0 | 2 | 3 | 3 | 0 | 1 | 5 |
| buyer.vat_id | 6 | 11% | 6 | 0 | 0 | 0 | 0 | 6 | 1 |
| lines.#.unit_code | 4 | 7% | 0 | 1 | 1 | 1 | 1 | 0 | 2 |
| seller.contact.phone | 3 | 6% | 0 | 0 | 0 | 2 | 0 | 1 | 0 |
| buyer.name | 3 | 6% | 0 | 0 | 0 | 0 | 0 | 3 | 3 |
| seller.address.street | 3 | 6% | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| buyer.electronic_address | 2 | 4% | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| delivery_date | 1 | 2% | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| seller.vat_id | 1 | 2% | 0 | 0 | 0 | 0 | 0 | 1 | 0 |

34 of 54 silent-error invoices have exactly one wrong field.
23 of 82 wrong fields are omissions (the model returned None for a value printed on the invoice).
Fixing only payment_terms, seller.electronic_address, seller.contact.name would make 23 more invoices fully correct (upper bound; single-error invoices only).

## Examples (expected -> extracted)

| field | invoice | layout | expected | extracted |
|---|---|---|---|---|
| seller.electronic_address | th_0003 | letter | `'sbruder@seip.com'` | `'N/A'` |
| payment_terms | ts_0003 | compact | `'3% Skonto bei Zahlung bis 10.02.2025, net...` | `None` |
| seller.contact.name | ts_0008 | erp | `'Franz Klemt'` | `'Putz Junitz AG & Co. KGaA'` |
| seller.contact.email | ts_0007 | compact | `'schusterjeannine@example.org'` | `'harryheydrich@weinhage.com'` |
| buyer.vat_id | th_0003 | letter | `'DE152846848'` | `None` |
| lines.#.unit_code | ts_0003 | compact | `'C62'` | `'H87'` |
| seller.contact.phone | ts_0016 | erp | `'+49 (0) 1719 383255'` | `'0'` |
| buyer.name | th_0005 | letter | `'Karz'` | `'Wulff e.G.'` |
| seller.address.street | th_0016 | freelancer | `'Susanna-Otto-Gasse 9-7'` | `'Anders · Susanna-Otto-Gasse 9-7'` |
| buyer.electronic_address | th_0033 | letter | `'mikerogge@seifert.com'` | `'caeciliacichorius@drewes.com'` |
