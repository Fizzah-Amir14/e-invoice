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
    
def test_fields_outside_the_schema_are_ignored():
    # Buyer has no contact in the schema: it never reaches the XML and is not scored
    a = {"buyer": {"name": "X GmbH"}}
    b = {"buyer": {"name": "X GmbH", "contact": {"phone": "N/A"}}}
    assert disagreements(a, b) == []


def test_every_ground_truth_field_is_a_schema_path():
    # Guard: the filter must never drop a field that the evaluation scores
    from src.agreement import SCHEMA_PATHS, shape
    from src.generate import build_invoice, make_generators
    from src.metrics import canonical, flatten

    fake, rng = make_generators(1)
    for i in range(20):
        truth = build_invoice(fake, rng, i).model_dump(mode="json")
        missing = {shape(k) for k in flatten(canonical(truth))} - SCHEMA_PATHS
        assert not missing, missing