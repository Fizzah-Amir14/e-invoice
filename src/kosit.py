"""Run the KoSIT validator on XML files and parse its reports.

Two ways to validate:
- validate(files):     starts Java per batch (slow start-up, ~40 s; good for batches)
- validate_bytes(xml): sends XML to a running validator daemon (~1-2 s; for the app)
"""
from __future__ import annotations

import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

VALIDATOR_DIR = Path("validator")
JAR = VALIDATOR_DIR / "validator-1.6.3-standalone.jar"
CONFIG = VALIDATOR_DIR / "config"
BATCH = 40          # files per Java call (keeps the Windows command line short)


@dataclass
class ValidationResult:
    file: Path
    accepted: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validator_available() -> bool:
    return JAR.exists() and (CONFIG / "scenarios.xml").exists()


def _messages(tree) -> tuple[list[str], list[str]]:
    """Errors and warnings from a KoSIT report (file tree or element)."""
    errors, warnings = [], []
    for fa in tree.xpath("//*[local-name()='failed-assert']"):      # business rules
        text = " ".join("".join(fa.xpath(".//*[local-name()='text']//text()")).split())
        msg = f"[{fa.get('id', '?')}] {text}"
        is_error = fa.get("flag") in ("fatal", "error")
        (errors if is_error else warnings).append(msg)
    for m in tree.xpath("//*[local-name()='message']"):             # XML schema errors
        text = " ".join("".join(m.itertext()).split())
        if m.get("level") in ("error", "fatal") and text not in errors:
            errors.append(f"[schema] {text}")
    return errors, warnings


def _parse_report(xml_file: Path, report: Path, log: str = "") -> ValidationResult:
    if not report.exists():
        detail = log.strip()[-1500:] or "no output"
        return ValidationResult(xml_file, False, [f"validator produced no report. Output: {detail}"])
    tree = etree.parse(str(report))
    accepted = bool(tree.xpath("//*[local-name()='accept']"))
    errors, warnings = _messages(tree)
    return ValidationResult(xml_file, accepted, errors, warnings)


def validate(files: list[Path], report_dir: Path) -> list[ValidationResult]:
    report_dir.mkdir(parents=True, exist_ok=True)
    for f in files:                                   # never read a stale report
        (report_dir / f"{f.stem}-report.xml").unlink(missing_ok=True)

    logs = []
    for i in range(0, len(files), BATCH):
        chunk = files[i:i + BATCH]
        cmd = ["java", "-jar", str(JAR.resolve()),
               "-s", str((CONFIG / "scenarios.xml").resolve()), "-r", str(CONFIG.resolve()),
               "-o", str(report_dir.resolve()), *(str(f.resolve()) for f in chunk)]
        proc = subprocess.run(cmd, capture_output=True, text=True, input="")
        logs.append(proc.stdout + proc.stderr)

    log = "\n".join(logs)
    return [_parse_report(f, report_dir / f"{f.stem}-report.xml", log) for f in files]


# ---- daemon mode ---------------------------------------------------------------

def daemon_url() -> str | None:
    return os.getenv("KOSIT_URL")            # e.g. http://localhost:8081


def daemon_available() -> bool:
    url = daemon_url()
    if not url:
        return False
    try:
        with urllib.request.urlopen(f"{url}/server/health", timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def validate_bytes(xml: bytes, name: str = "invoice.xml") -> ValidationResult:
    """Validate one XML document with the running daemon. 200 = accepted, 406 = rejected."""
    request = urllib.request.Request(f"{daemon_url()}/{name}", data=xml, method="POST",
                                     headers={"Content-Type": "application/xml"})
    try:
        with urllib.request.urlopen(request, timeout=60) as resp:
            status, body = resp.status, resp.read()
    except urllib.error.HTTPError as e:      # 406 arrives as an HTTPError
        status, body = e.code, e.read()

    if status not in (200, 406):
        return ValidationResult(Path(name), False,
                                [f"validator daemon returned HTTP {status}: {body[:300]!r}"])
    try:
        errors, warnings = _messages(etree.fromstring(body))
    except etree.XMLSyntaxError:
        errors, warnings = [], []
    return ValidationResult(Path(name), status == 200, errors, warnings)