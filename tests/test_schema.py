from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.schema import Invoice


def valid_invoice() -> dict:
    return {
        "number": "RE-2026-0042",
        "issue_date": "2026-11-25",
        "due_date": "2026-12-09",
        "buyer_reference": "04011000-12345-34",
        "seller": {
            "name": "Muster GmbH",
            "vat_id": "DE123456789",
            "electronic_address": "rechnung@muster.de",
            "address": {"street": "Hauptstraße 1", "city": "Berlin", "post_code": "10115"},
            "contact": {"name": "Anna Schmidt", "phone": "+49 30 123456", "email": "anna@muster.de"},
        },
        "buyer": {
            "name": "Beispiel AG",
            "electronic_address": "einkauf@beispiel.de",
            "address": {"city": "München", "post_code": "80331"},
        },
        "iban": "DE89 3704 0044 0532 0130 00",
        "lines": [
            {"line_id": "1", "quantity": "3", "net_price": "99.99",
             "line_net_amount": "299.97", "vat_rate": "19", "item_name": "Beratung"},
        ],
        "vat_breakdown": [
            {"rate": "19", "taxable_amount": "299.97", "tax_amount": "56.99"},
        ],
        "totals": {
            "sum_line_net": "299.97", "total_without_vat": "299.97",
            "total_vat": "56.99", "total_with_vat": "356.96", "amount_due": "356.96",
        },
    }


def test_valid_invoice_passes():
    inv = Invoice.model_validate(valid_invoice())
    assert inv.totals.total_with_vat == Decimal("356.96")
    assert inv.iban == "DE89370400440532013000"   # spaces removed


def test_wrong_total_is_rejected():
    data = valid_invoice()
    data["totals"]["total_with_vat"] = "999.99"
    with pytest.raises(ValidationError, match="BT-112"):
        Invoice.model_validate(data)


def test_bad_iban_is_rejected():
    data = valid_invoice()
    data["iban"] = "DE00370400440532013000"
    with pytest.raises(ValidationError, match="IBAN"):
        Invoice.model_validate(data)


def test_wrong_vat_amount_is_rejected():
    data = valid_invoice()
    data["vat_breakdown"][0]["tax_amount"] = "50.00"
    with pytest.raises(ValidationError, match="VAT"):
        Invoice.model_validate(data)
        
def test_empty_post_code_is_rejected():
    data = valid_invoice()
    data["buyer"]["address"]["post_code"] = ""
    with pytest.raises(ValidationError, match="post_code"):
        Invoice.model_validate(data)