"""Field-level comparison of an extraction against the ground truth."""
from __future__ import annotations

from decimal import Decimal

# Compared ignoring case, extra spaces and a trailing full stop.
TEXT_FIELDS = {"payment_terms", "item_name", "name", "street", "city"}
# Not printed on the invoice / constant in v1: never scored.
NOT_SCORED = {"type_code", "currency", "payment_means_code", "vat_category", "category", "country_code"}


def _sort_key(v):
    """Sort numbers numerically, everything else as text."""
    try:
        return (0, Decimal(str(v)))
    except Exception:
        return (1, str(v))


def canonical(data: dict | None) -> dict:
    """Put unordered lists in a fixed order, so position never counts as an error."""
    if not data:
        return {}
    data = dict(data)
    if isinstance(data.get("vat_breakdown"), list):
        data["vat_breakdown"] = sorted(data["vat_breakdown"], key=lambda v: _sort_key(v.get("rate")))
    if isinstance(data.get("lines"), list):
        data["lines"] = sorted(data["lines"], key=lambda l: _sort_key(l.get("line_id")))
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
    """19 == '19.00'."""
    if v is None:
        return None
    try:
        return str(Decimal(str(v)).normalize())
    except Exception:
        return str(v).strip()


def _field(path: str) -> str:
    return path.rsplit(".", 1)[-1]


def _text(v):
    return None if v is None else " ".join(str(v).casefold().split()).rstrip(".")


def field_matches(path: str, expected, got) -> bool:
    if _field(path) in TEXT_FIELDS:
        return _text(expected) == _text(got)
    return norm(expected) == norm(got)


def scored(truth: dict) -> dict:
    """Flattened ground-truth fields that count."""
    return {k: v for k, v in flatten(canonical(truth)).items() if _field(k) not in NOT_SCORED}


def compare(truth: dict, pred: dict | None) -> tuple[int, int, list[tuple[str, object, object]]]:
    """Return (correct, total, [(field, expected, extracted), ...])."""
    t = scored(truth)
    p = flatten(canonical(pred))
    wrong = [(k, t[k], p.get(k)) for k in t if not field_matches(k, t[k], p.get(k))]
    return len(t) - len(wrong), len(t), wrong