from src.normalize import normalize


def test_german_amount():
    assert normalize({"total_vat": "1.234,56 €"})["total_vat"] == "1234.56"


def test_plain_amount_unchanged():
    assert normalize({"net_price": "56.79"})["net_price"] == "56.79"


def test_float_kept_exact():
    assert normalize({"net_price": 454.32})["net_price"] == "454.32"


def test_german_date():
    assert normalize({"issue_date": "05.03.2026"})["issue_date"] == "2026-03-05"


def test_iban_spaces_removed():
    assert normalize({"iban": "de89 3704 0044 0532 0130 00"})["iban"] == "DE89370400440532013000"


def test_empty_optional_becomes_none():
    assert normalize({"vat_id": ""})["vat_id"] is None


def test_empty_required_stays_empty():
    assert normalize({"post_code": ""})["post_code"] == ""


def test_nested_line_quantity():
    out = normalize({"lines": [{"quantity": "7,5"}]})
    assert out["lines"][0]["quantity"] == "7.5"
def test_quantity_with_unit():
    assert normalize({"quantity": "5 Stk."})["quantity"] == "5"
    assert normalize({"quantity": "7,5 Std."})["quantity"] == "7.5"


def test_tax_number_spaces_removed():
    assert normalize({"tax_number": "12 / 345 / 67890"})["tax_number"] == "12/345/67890"