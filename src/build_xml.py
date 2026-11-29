"""Build XRechnung XML from ground-truth JSON and validate it with KoSIT.

Usage:  python -m src.build_xml --limit 10
"""
from __future__ import annotations

import argparse
from pathlib import Path

from src.kosit import validate, validator_available
from src.schema import Invoice
from src.ubl import build_ubl

DATA = Path("data/synthetic")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    out = DATA / "xml"
    out.mkdir(parents=True, exist_ok=True)
    xml_files = []
    for jf in sorted((DATA / "json").glob("invoice_*.json"))[: args.limit]:
        inv = Invoice.model_validate_json(jf.read_text(encoding="utf-8"))
        xml_path = out / f"{jf.stem}.xml"
        xml_path.write_bytes(build_ubl(inv))
        xml_files.append(xml_path)
    print(f"Built {len(xml_files)} XML files in {out}")

    if not validator_available():
        print("KoSIT validator not found in validator/ - skipping validation")
        return

    results = validate(xml_files, DATA / "reports")
    accepted = sum(r.accepted for r in results)
    for r in results:
        if not r.accepted:
            print(f"\nREJECTED {r.file.name}")
            for e in r.errors[:5]:
                print(f"   - {e[:160]}")
    warn_count = sum(len(r.warnings) for r in results)
    print(f"\n{accepted}/{len(results)} accepted by KoSIT ({warn_count} warnings in total)")


if __name__ == "__main__":
    main()