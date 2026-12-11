"""REST API around the conversion pipeline.

Run:   python -m uvicorn src.api:app --port 8000
Docs:  http://localhost:8000/docs
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response

from src.kosit import daemon_available
from src.service import DEFAULT_MODEL, convert_pdf

MAX_BYTES = 5 * 1024 * 1024
MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}

app = FastAPI(
    title="Rechnung2X",
    description="German PDF invoice -> EN 16931 / XRechnung 3.0 UBL, validated with KoSIT. "
                "Synthetic demo: do not upload real invoices with personal data.",
    version="1.0.1",
)


def _xml_text(xml) -> str | None:
    if xml is None:
        return None
    return xml.decode("utf-8") if isinstance(xml, bytes) else str(xml)


def _llm_configured() -> bool:
    return bool(os.getenv("GROQ_API_KEY"))


async def _run(file: UploadFile, model: str):
    if model not in MODELS:
        raise HTTPException(400, f"model must be one of {sorted(MODELS)}")
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "PDF larger than 5 MB")
    if not content.startswith(b"%PDF"):
        raise HTTPException(400, "file is not a PDF")
    if not _llm_configured():
        raise HTTPException(
            503, "GROQ_API_KEY is not set on the server; see .env.example"
        )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "invoice.pdf"
        path.write_bytes(content)
        return convert_pdf(path, model=model)


@app.get("/health")
def health() -> dict:
    """Liveness, KoSIT validator daemon status, and whether an LLM key is set."""
    return {
        "status": "ok",
        "validator": daemon_available(),
        "llm_configured": _llm_configured(),
    }


@app.post("/convert")
async def convert(file: UploadFile = File(...), model: str = DEFAULT_MODEL) -> dict:
    """Full result: stage, extracted data, validator messages and the XML."""
    r = await _run(file, model)
    return {
        "stage": r.stage,
        "accepted": r.stage == "accepted",
        "errors": list(r.errors or []),
        "warnings": list(r.warnings or []),
        "latency_s": r.latency_s,
        "data": r.data,
        "xml": _xml_text(r.xml),
    }


@app.post("/convert.xml")
async def convert_xml(file: UploadFile = File(...), model: str = DEFAULT_MODEL) -> Response:
    """Only the XRechnung XML; 422 if the invoice did not pass validation."""
    r = await _run(file, model)
    if r.stage != "accepted" or r.xml is None:
        raise HTTPException(422, {"stage": r.stage, "errors": list(r.errors or [])})
    return Response(_xml_text(r.xml), media_type="application/xml")