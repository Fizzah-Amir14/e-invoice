from src.agreement import disagreements


def test_identical_extractions_agree():
    a = {"number": "R1", "lines": [{"line_id": "1", "quantity": "2"}]}
    assert disagreements(a, dict(a)) == []


def test_different_value_is_a_disagreement():
    assert disagreements({"buyer_reference": "PO-1"}, {"buyer_reference": "074883"}) == ["buyer_reference"]


def test_formatting_only_differences_agree():
    a = {"seller": {"name": "Muster GmbH", "contact": {"phone": "+49 30 1234"}}}
    b = {"seller": {"name": "MUSTER GmbH", "contact": {"phone": "+4930 1234"}}}
    assert disagreements(a, b) == []


def test_missing_field_on_one_side_is_a_disagreement():
    assert disagreements({"iban": "DE89370400440532013000"}, {}) == ["iban"]


def test_line_order_does_not_matter():
    a = {"lines": [{"line_id": "1", "quantity": "2"}, {"line_id": "2", "quantity": "5"}]}
    b = {"lines": [{"line_id": "2", "quantity": "5"}, {"line_id": "1", "quantity": "2"}]}
    assert disagreements(a, b) == []