import pytest
from dotenv import load_dotenv
from lxml import etree

from src.generate import build_invoice, make_generators
from src.kosit import daemon_available, validate, validate_bytes, validator_available
from src.ubl import CUSTOMIZATION_ID, NS, build_ubl

load_dotenv()          # reads KOSIT_URL from .env, so the daemon test can find the daemon


def _invoice():
    fake, rng = make_generators(21)
    return build_invoice(fake, rng, 1)


def _without_buyer_reference() -> bytes:
    """A valid invoice with BT-10 removed; XRechnung rule BR-DE-15 must reject it."""
    root = etree.fromstring(build_ubl(_invoice()))
    root.remove(root.find("cbc:BuyerReference", NS))
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def test_core_fields_are_mapped():
    inv = _invoice()
    root = etree.fromstring(build_ubl(inv))

    def x(path):
        return root.xpath(path, namespaces=NS)

    assert x("string(cbc:CustomizationID)") == CUSTOMIZATION_ID
    assert x("string(cbc:ID)") == inv.number
    assert x("string(cbc:BuyerReference)") == inv.buyer_reference
    assert x("string(cac:LegalMonetaryTotal/cbc:PayableAmount)") == f"{inv.totals.amount_due:.2f}"
    assert len(x("cac:InvoiceLine")) == len(inv.lines)
    assert len(x("cac:TaxTotal/cac:TaxSubtotal")) == len(inv.vat_breakdown)


@pytest.mark.skipif(not validator_available(), reason="KoSIT validator not installed")
def test_kosit_accepts_ground_truth(tmp_path):
    xml = tmp_path / "invoice.xml"
    xml.write_bytes(build_ubl(_invoice()))
    [result] = validate([xml], tmp_path / "reports")
    assert result.accepted, result.errors


@pytest.mark.skipif(not validator_available(), reason="KoSIT validator not installed")
def test_kosit_rejects_missing_buyer_reference(tmp_path):
    xml = tmp_path / "broken.xml"
    xml.write_bytes(_without_buyer_reference())
    [result] = validate([xml], tmp_path / "reports")
    assert not result.accepted
    assert any("BR-DE-15" in e for e in result.errors), result.errors


@pytest.mark.skipif(not daemon_available(), reason="KoSIT daemon not running")
def test_daemon_accepts_and_rejects():
    assert validate_bytes(build_ubl(_invoice())).accepted

    result = validate_bytes(_without_buyer_reference())
    assert not result.accepted
    assert any("BR-DE-15" in e for e in result.errors), result.errors