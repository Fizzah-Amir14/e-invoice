"""Run KoSIT in the project folder and in a temp folder; show where reports end up.

Usage:  python -m scripts.debug_kosit
"""
import subprocess
import tempfile
import time
from pathlib import Path

from src.generate import build_invoice, make_generators
from src.kosit import CONFIG, JAR
from src.ubl import build_ubl

fake, rng = make_generators(21)
xml_bytes = build_ubl(build_invoice(fake, rng, 1))


def run(folder: Path, label: str) -> None:
    reports = folder / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    xml = folder / "invoice.xml"
    xml.write_bytes(xml_bytes)
    cmd = ["java", "-jar", str(JAR.resolve()),
           "-s", str((CONFIG / "scenarios.xml").resolve()), "-r", str(CONFIG.resolve()),
           "-o", str(reports.resolve()), str(xml.resolve())]
    start = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    print(f"\n===== {label} =====")
    print("folder:", folder.resolve())
    print("return code:", proc.returncode, f"({time.time() - start:.0f}s)")
    print("stdout:", proc.stdout[-1500:] or "(empty)")
    print("stderr:", proc.stderr[-1500:] or "(empty)")
    print("files in reports:", [p.name for p in reports.glob("*")] or "(none)")
    print("files in folder:", [p.name for p in folder.glob("*")])


run(Path("data/debug"), "PROJECT FOLDER")
run(Path(tempfile.mkdtemp()), "TEMP FOLDER")

recent = [p for p in Path(".").rglob("*-report.*") if time.time() - p.stat().st_mtime < 300]
print("\nreport files written in the project in the last 5 minutes:")
for p in recent:
    print("  ", p)