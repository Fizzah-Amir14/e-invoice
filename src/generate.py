"""Generate synthetic German invoices with exact ground truth.

Usage:  python -m src.generate --n 100 --seed 42
"""
from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from faker import Faker

from src.schema import Invoice, r2

# (item name, UN/ECE unit code, price range in EUR, VAT rate)
ITEMS = [
    ("Beratungsleistung", "HUR", (60, 180), 19),
    ("Softwarelizenz (12 Monate)", "C62", (200, 2500), 19),
    ("Wartungsvertrag", "C62", (100, 900), 19),
    ("Druckerpapier A4, 500 Blatt", "H87", (4, 9), 19),
    ("Schulung (Tagessatz)", "DAY", (600, 1800), 19),
    ("Porto + Versandkosten", "C62", (5, 30), 19),
    ("Fachbuch", "H87", (20, 90), 7),
    ("Lebensmittel (Lieferung)", "H87", (5, 40), 7),
]

DATE_START = date(2025, 1, 1)
DATE_END = date(2026, 10, 31)


def make_generators(seed: int) -> tuple[Faker, random.Random]:
    fake = Faker("de_DE")
    fake.seed_instance(seed)
    return fake, random.Random(seed)


def _address(fake: Faker) -> dict:
    return {
        "street": fake.street_address(),
        "city": fake.city(),
        "post_code": fake.postcode(),
        "country_code": "DE",
    }


def _vat_id(rng: random.Random) -> str:
    return f"DE{rng.randint(100_000_000, 999_999_999)}"


def _tax_number(rng: random.Random) -> str:
    """German Steuernummer, e.g. 12/345/67890 (a distractor next to the VAT ID)."""
    return f"{rng.randint(10, 99)}/{rng.randint(100, 999)}/{rng.randint(10000, 99999)}"


def _invoice_number(rng: random.Random, issue: date, index: int) -> str:
    formats = [
        f"RE-{issue.year}-{index:04d}",
        f"{issue:%Y%m}{index:03d}",
        f"R{rng.randint(10000, 99999)}",
    ]
    return rng.choice(formats)


def _lines(rng: random.Random) -> list[dict]:
    # 18 and 25 lines force two-page PDFs
    n_lines = rng.choices([1, 2, 3, 5, 8, 12, 18, 25], weights=[3, 4, 4, 3, 2, 1, 1, 1])[0]
    lines = []
    for i in range(1, n_lines + 1):
        name, unit, (lo, hi), rate = rng.choice(ITEMS)
        if unit == "HUR":
            qty = Decimal(rng.randint(2, 80)) / 2      # half hours allowed
        else:
            qty = Decimal(rng.randint(1, 20))
        price = Decimal(rng.randint(lo * 100, hi * 100)) / 100
        lines.append({
            "line_id": str(i),
            "quantity": qty,
            "unit_code": unit,
            "net_price": price,
            "line_net_amount": r2(qty * price),
            "vat_rate": Decimal(rate),
            "item_name": name,
        })
    return lines


def build_invoice(fake: Faker, rng: random.Random, index: int) -> Invoice:
    issue = fake.date_between(start_date=DATE_START, end_date=DATE_END)
    due = issue + timedelta(days=rng.choice([14, 30]))
    delivery = issue - timedelta(days=rng.randint(0, 14))

    terms = None
    if rng.random() < 0.4:
        pct = rng.choice([2, 3])
        skonto_date = issue + timedelta(days=10)
        terms = (f"{pct}% Skonto bei Zahlung bis {skonto_date:%d.%m.%Y}, "
                 f"netto bis {due:%d.%m.%Y}")

    lines = _lines(rng)

    by_rate: dict[Decimal, Decimal] = {}
    for line in lines:
        by_rate[line["vat_rate"]] = by_rate.get(line["vat_rate"], Decimal("0")) + line["line_net_amount"]
    breakdown = [
        {"rate": rate, "taxable_amount": base, "tax_amount": r2(base * rate / 100)}
        for rate, base in sorted(by_rate.items(), reverse=True)
    ]

    net = sum((l["line_net_amount"] for l in lines), Decimal("0"))
    vat = sum((b["tax_amount"] for b in breakdown), Decimal("0"))

    data = {
        "number": _invoice_number(rng, issue, index),
        "issue_date": issue,
        "due_date": due,
        "delivery_date": delivery,
        "buyer_reference": f"PO-{rng.randint(100000, 999999)}",  # B2B: order reference
        "payment_terms": terms,
        "seller": {
            "name": fake.company(),
            "vat_id": _vat_id(rng),
            "tax_number": _tax_number(rng) if rng.random() < 0.6 else None,
            "electronic_address": fake.company_email(),
            "address": _address(fake),
            "contact": {"name": fake.name(), "phone": fake.phone_number(), "email": fake.email()},
        },
        "buyer": {
            "name": fake.company(),
            "vat_id": _vat_id(rng) if rng.random() < 0.7 else None,
            "electronic_address": fake.company_email(),
            "address": _address(fake),
        },
        "iban": fake.iban(),
        "lines": lines,
        "vat_breakdown": breakdown,
        "totals": {
            "sum_line_net": net,
            "total_without_vat": net,
            "total_vat": vat,
            "total_with_vat": net + vat,
            "amount_due": net + vat,
        },
    }
    return Invoice.model_validate(data)   # refuses to save an invalid invoice


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic/json"))
    args = parser.parse_args()

    fake, rng = make_generators(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    for i in range(1, args.n + 1):
        inv = build_invoice(fake, rng, i)
        path = args.out / f"invoice_{i:04d}.json"
        path.write_text(inv.model_dump_json(indent=2), encoding="utf-8")
    print(f"Wrote {args.n} invoices to {args.out}")


if __name__ == "__main__":
    main()
