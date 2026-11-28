"""German display formats for invoices."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

UNIT_LABELS = {"H87": "Stk.", "C62": "pausch.", "HUR": "Std.", "DAY": "Tag(e)"}


def eur(value: Decimal) -> str:
    """1234.5 -> '1.234,50'"""
    s = f"{Decimal(value):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def qty(value: Decimal) -> str:
    """7.5 -> '7,5', 20 -> '20'"""
    s = format(Decimal(value).normalize(), "f")
    return s.replace(".", ",")


def de_date(value: date) -> str:
    """2026-11-25 -> '25.11.2026'"""
    return f"{value:%d.%m.%Y}"


def iban(value: str) -> str:
    """Group in blocks of four, as printed on invoices."""
    return " ".join(value[i:i + 4] for i in range(0, len(value), 4))


def unit_label(code: str) -> str:
    return UNIT_LABELS.get(code, code)