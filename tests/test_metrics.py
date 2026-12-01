from src.metrics import compare


def test_vat_breakdown_order_does_not_count():
    truth = {"vat_breakdown": [{"rate": "19", "tax_amount": "2600.03"},
                               {"rate": "7", "tax_amount": "31.80"}]}
    pred = {"vat_breakdown": [{"rate": 7, "tax_amount": 31.8},
                              {"rate": 19, "tax_amount": 2600.03}]}
    correct, total, wrong = compare(truth, pred)
    assert wrong == [] and correct == total == 4


def test_line_order_does_not_count():
    truth = {"lines": [{"line_id": "1", "item_name": "A"}, {"line_id": "2", "item_name": "B"}]}
    pred = {"lines": [{"line_id": "2", "item_name": "B"}, {"line_id": "1", "item_name": "A"}]}
    assert compare(truth, pred)[2] == []


def test_real_error_is_still_counted():
    truth = {"seller": {"electronic_address": "a@x.de"}}
    pred = {"seller": {"electronic_address": "b@y.de"}}
    correct, total, wrong = compare(truth, pred)
    assert (correct, total) == (0, 1)
    assert wrong[0][0] == "seller.electronic_address"


def test_missing_field_counts_as_wrong():
    correct, total, _ = compare({"iban": "DE89370400440532013000"}, {})
    assert (correct, total) == (0, 1)