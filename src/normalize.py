"""Clean up common formatting slips in LLM output before validation."""
from __future__ import annotations

import re

AMOUNT_KEYS = {"quantity", "net_price", "line_net_amount", "vat_rate", "rate",
               "taxable_amount", "tax_amount", "sum_line_net", "total_without_vat",
               "total_vat", "total_with_vat", "amount_due"}
DATE_KEYS = {"issue_date", "due_date", "delivery_date"}
OPTIONAL_KEYS = {"street", "vat_id", "tax_number", "iban", "payment_terms",
                 "due_date", "delivery_date"}
NO_SPACE_KEYS = {"iban", "vat_id", "tax_number"}      # identifiers printed with spaces
GERMAN_NUMBER = re.compile(r"-?(\d{1,3}(\.\d{3})+|\d+),\d+")
NUMBER_WITH_UNIT = re.compile(r"(-?[\d.,]+)\s*[A-Za-zÄÖÜäöüß().]+")   # "5 Stk." / "7,5 Std."


def _number(v, key: str | None = None):
    if isinstance(v, float):
        return repr(v)                     # 454.32 -> "454.32", no float noise
    if not isinstance(v, str):
        return v
    s = v.replace("€", "").replace("EUR", "").replace("%", "").strip()
    if key == "quantity":                  # "5 Stk." -> "5": unit is a separate field
        m = NUMBER_WITH_UNIT.fullmatch(s)
        if m:
            s = m.group(1)
    s = s.replace(" ", "")
    if GERMAN_NUMBER.fullmatch(s):         # "1.234,56" -> "1234.56"
        s = s.replace(".", "").replace(",", ".")
    return s


def _date(v):
    if isinstance(v, str):
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", v.strip())
        if m:                              # "05.03.2026" -> "2026-03-05"
            day, month, year = m.groups()
            return f"{year}-{int(month):02d}-{int(day):02d}"
    return v


def normalize(obj, key: str | None = None):
    if isinstance(obj, dict):
        return {k: normalize(v, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [normalize(v, key) for v in obj]
    if key in AMOUNT_KEYS:
        obj = _number(obj, key)
    elif key in DATE_KEYS:
        obj = _date(obj)
    elif key in NO_SPACE_KEYS and isinstance(obj, str):
        obj = obj.replace(" ", "").upper()  # "12 / 345 / 67890" -> "12/345/67890"
    if key in OPTIONAL_KEYS and obj == "":
        return None                        # empty optional field = not present
    return obj                             # empty required field stays "" -> schema rejects it