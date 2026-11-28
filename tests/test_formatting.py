# tests/test_formatting.py
from datetime import date
from decimal import Decimal

from src.formatting import de_date, eur, iban, qty


def test_eur():
    assert eur(Decimal("1234.5")) == "1.234,50"
    assert eur(Decimal("0.07")) == "0,07"
    assert eur(Decimal("1234567.89")) == "1.234.567,89"


def test_qty():
    assert qty(Decimal("7.5")) == "7,5"
    assert qty(Decimal("20")) == "20"


def test_de_date():
    assert de_date(date(2026, 11, 25)) == "25.11.2026"


def test_iban():
    assert iban("DE89370400440532013000") == "DE89 3704 0044 0532 0130 00"