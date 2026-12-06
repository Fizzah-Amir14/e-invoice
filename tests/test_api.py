from types import SimpleNamespace

from fastapi.testclient import TestClient

import src.api as api

client = TestClient(api.app)
PDF = b"%PDF-1.7\n%fake\n"


def fake_result(stage="accepted"):
    return SimpleNamespace(stage=stage, errors=[] if stage == "accepted" else ["BR-S-02"],
                           warnings=[], latency_s=0.1, data={"number": "R1"},
                           xml=b"<Invoice/>" if stage == "accepted" else None)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_rejects_non_pdf():
    r = client.post("/convert", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_rejects_unknown_model():
    r = client.post("/convert?model=gpt-5", files={"file": ("a.pdf", PDF, "application/pdf")})
    assert r.status_code == 400


def test_convert_returns_result(monkeypatch):
    monkeypatch.setattr(api, "convert_pdf", lambda path, model: fake_result())
    r = client.post("/convert", files={"file": ("a.pdf", PDF, "application/pdf")})
    body = r.json()
    assert r.status_code == 200 and body["accepted"] and body["xml"] == "<Invoice/>"


def test_convert_xml_422_when_rejected(monkeypatch):
    monkeypatch.setattr(api, "convert_pdf", lambda path, model: fake_result("kosit_rejected"))
    r = client.post("/convert.xml", files={"file": ("a.pdf", PDF, "application/pdf")})
    assert r.status_code == 422