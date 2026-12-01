"""Field-level comparison of an extraction against the ground truth."""
from __future__ import annotations

from decimal import Decimal


def _key(v):
    """Sort numbers numerically, everything else as text."""
    try:
        return (0, Decimal(str(v)))
    except Exception:
        return (1, str(v))


def canonical(data: dict | None) -> dict:
    """Put unordered lists in a fixed order, so position never counts as an error.

    vat_breakdown: one entry per VAT rate -> order by rate
    lines:         order by line id (the id printed on the invoice)
    """
    if not data:
        return {}
    data = dict(data)
    if isinstance(data.get("vat_breakdown"), list):
        data["vat_breakdown"] = sorted(data["vat_breakdown"], key=lambda v: _key(v.get("rate")))
    if isinstance(data.get("lines"), list):
        data["lines"] = sorted(data["lines"], key=lambda l: _key(l.get("line_id")))
    return data


def flatten(value, prefix: str = "") -> dict:
    """{'seller': {'name': 'X'}} -> {'seller.name': 'X'}"""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            out.update(flatten(v, f"{prefix}{k}."))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out.update(flatten(v, f"{prefix}{i}."))
    else:
        out[prefix[:-1]] = value
    return out


def norm(v):
    """19 == '19.00', ' Berlin ' == 'Berlin'."""
    if v is None:
        return None
    try:
        return str(Decimal(str(v)).normalize())
    except Exception:
        return str(v).strip()


def compare(truth: dict, pred: dict | None) -> tuple[int, int, list[tuple[str, object, object]]]:
    """Return (correct, total, [(field, expected, extracted), ...])."""
    t = flatten(canonical(truth))
    p = flatten(canonical(pred))
    wrong = [(k, t[k], p.get(k)) for k in t if norm(t[k]) != norm(p.get(k))]
    return len(t) - len(wrong), len(t), wrong