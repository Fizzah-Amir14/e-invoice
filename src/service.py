"""Convert one PDF end to end. Shared by the demo app and (later) the API."""
from __future__ import annotations

import hashlib
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from src.dataset import extract_text
from src.extract import extract_from_text
from src.kosit import validate, validator_available
from src.normalize import normalize
from src.schema import Invoice
from src.ubl import build_ubl
from src.kosit import daemon_available, validate, validate_bytes, validator_available

DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_TEXT_METHOD = "pymupdf"


@dataclass
class ConversionResult:
    stage: str                     # no_json | schema_invalid | xml_built | kosit_rejected | accepted
    text: str                      # what the model saw
    data: dict | None = None       # extracted fields (after normalisation)
    xml: bytes | None = None       # XRechnung XML, if it could be built
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    latency_s: float = 0.0


def _schema_errors(e: ValidationError) -> list[str]:
    return [f"{'.'.join(str(p) for p in err['loc']) or '(invoice)'}: {err['msg']}"
            for err in e.errors()]


def convert_pdf(pdf_path: Path, model: str = DEFAULT_MODEL,
                text_method: str = DEFAULT_TEXT_METHOD) -> ConversionResult:
    text = extract_text(pdf_path, text_method)
    cache_key = "upload_" + hashlib.sha256(pdf_path.read_bytes()).hexdigest()[:16]
    r = extract_from_text(text, model, cache_key, text_method)

    if r.data is None:
        return ConversionResult("no_json", text, errors=[r.error or "no JSON returned"],
                                latency_s=r.latency_s)

    data = normalize(r.data)
    try:
        inv = Invoice.model_validate(data)
    except ValidationError as e:
        return ConversionResult("schema_invalid", text, data, errors=_schema_errors(e),
                                latency_s=r.latency_s)

        xml = build_ubl(inv)
    if daemon_available():                       # fast path: validator already running
        res = validate_bytes(xml)
    elif validator_available():                  # slow path: start Java once
        with tempfile.TemporaryDirectory() as tmp:
            xml_file = Path(tmp) / "invoice.xml"
            xml_file.write_bytes(xml)
            [res] = validate([xml_file], Path(tmp) / "reports")
    else:
        return ConversionResult("xml_built", text, data, xml,
                                warnings=["KoSIT validator not installed"], latency_s=r.latency_s)

    stage = "accepted" if res.accepted else "kosit_rejected"
    return ConversionResult(stage, text, data, xml, res.errors, res.warnings, r.latency_s)