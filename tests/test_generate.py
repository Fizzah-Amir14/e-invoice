from decimal import Decimal

from src.generate import build_invoice, make_generators


def _make(seed: int, n: int = 50):
    fake, rng = make_generators(seed)
    return [build_invoice(fake, rng, i) for i in range(1, n + 1)]


def test_same_seed_gives_same_invoices():
    a = [inv.model_dump_json() for inv in _make(1)]
    b = [inv.model_dump_json() for inv in _make(1)]
    assert a == b


def test_different_seeds_differ():
    assert _make(1, 5)[0].number != _make(2, 5)[0].number or \
           _make(1, 5)[0].seller.name != _make(2, 5)[0].seller.name


def test_both_vat_rates_appear():
    rates = {v.rate for inv in _make(3, 100) for v in inv.vat_breakdown}
    assert {Decimal("19"), Decimal("7")} <= rates


def test_skonto_appears_sometimes():
    invoices = _make(4, 100)
    with_skonto = sum(1 for inv in invoices if inv.payment_terms)
    assert 20 <= with_skonto <= 60