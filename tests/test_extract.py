from src import extract
from src.dataset import Example
from src.generate import build_invoice, make_generators


def _example() -> Example:
    fake, rng = make_generators(5)
    inv = build_invoice(fake, rng, 1)
    return Example("invoice_0001", "classic", "dummy text", inv)


def test_extract_parses_and_caches(monkeypatch, tmp_path):
    ex = _example()
    calls = []

    def fake_llm(model, system, user):
        calls.append(model)
        return ex.truth.model_dump_json(), 100, 50

    monkeypatch.setattr(extract, "call_llm", fake_llm)
    monkeypatch.setattr(extract, "CACHE_DIR", tmp_path)

    first = extract.extract(ex, "test-model")
    second = extract.extract(ex, "test-model")

    assert first.error is None
    assert first.data["number"] == ex.truth.number
    assert second.data == first.data
    assert len(calls) == 1          # second result came from the cache


def test_invalid_json_is_recorded(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "call_llm", lambda m, s, u: ("not json", 10, 5))
    monkeypatch.setattr(extract, "CACHE_DIR", tmp_path)

    r = extract.extract(_example(), "test-model")
    assert r.data is None
    assert r.error.startswith("invalid JSON")


def test_schema_prompt_has_no_titles():
    assert '"title"' not in extract.compact_schema()