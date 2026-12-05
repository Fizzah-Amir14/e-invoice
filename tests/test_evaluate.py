from src.evaluate import arithmetic_ok, line_f1
from src.metrics import compare


def _inv():
    return {
        "lines": [{"line_id": "1", "quantity": "2", "net_price": "10.00", "line_net_amount": "20.00",
                   "vat_rate": "19", "item_name": "A"},
                  {"line_id": "2", "quantity": "1", "net_price": "5.00", "line_net_amount": "5.00",
                   "vat_rate": "19", "item_name": "B"}],
        "vat_breakdown": [{"rate": "19", "taxable_amount": "25.00", "tax_amount": "4.75"}],
        "totals": {"total_without_vat": "25.00", "total_vat": "4.75", "total_with_vat": "29.75"},
    }


def test_arithmetic_ok_and_broken():
    good = _inv()
    assert arithmetic_ok(good)
    bad = _inv()
    bad["totals"]["total_with_vat"] = "30.00"
    assert not arithmetic_ok(bad)


def test_line_f1_perfect_and_partial():
    truth = _inv()
    assert line_f1(truth, truth) == 1.0
    pred = _inv()
    pred["lines"][1]["quantity"] = "3"           # one of two lines wrong
    assert line_f1(truth, pred) == 0.5


def test_text_fields_ignore_case_and_spaces():
    truth = {"seller": {"name": "Muster GmbH"}, "payment_terms": "2% Skonto bis 01.12.2026"}
    pred = {"seller": {"name": "MUSTER  GmbH"}, "payment_terms": "2% Skonto bis 01.12.2026."}
    assert compare(truth, pred)[2] == []


def test_ids_stay_exact():
    assert compare({"iban": "DE89370400440532013000"}, {"iban": "DE89370400440532013001"})[0] == 0


def test_constant_fields_not_scored():
    correct, total, _ = compare({"currency": "EUR", "number": "R1"}, {"number": "R1"})
    assert (correct, total) == (1, 1)