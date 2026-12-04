"""Map an Invoice to XRechnung 3.0 UBL XML."""
from __future__ import annotations

from decimal import Decimal

from lxml import etree

from src.schema import Address, Invoice, Party

NS = {
    "ubl": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}
CUSTOMIZATION_ID = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
PROFILE_ID = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"


def _el(parent, prefix: str, tag: str, text=None, **attrs):
    el = etree.SubElement(parent, f"{{{NS[prefix]}}}{tag}", **attrs)
    if text is not None:
        el.text = str(text)
    return el


def _cbc(parent, tag, text=None, **attrs):
    return _el(parent, "cbc", tag, text, **attrs)


def _cac(parent, tag):
    return _el(parent, "cac", tag)


def _amount(parent, tag, value, currency):
    return _cbc(parent, tag, f"{Decimal(value):.2f}", currencyID=currency)


def _num(value) -> str:
    """Quantities and percentages without trailing zeros: 19.00 -> '19'."""
    return format(Decimal(value).normalize(), "f")


def _address(parent, a: Address) -> None:
    pa = _cac(parent, "PostalAddress")
    if a.street:
        _cbc(pa, "StreetName", a.street)               # BT-35 / BT-50
    _cbc(pa, "CityName", a.city)                       # BT-37 / BT-52
    _cbc(pa, "PostalZone", a.post_code)                # BT-38 / BT-53
    _cbc(_cac(pa, "Country"), "IdentificationCode", a.country_code)


def _party(parent, p: Party):
    party = _cac(parent, "Party")
    _cbc(party, "EndpointID", p.electronic_address, schemeID="EM")   # BT-34 / BT-49
    _address(party, p.address)
    if p.vat_id:
        pts = _cac(party, "PartyTaxScheme")
        _cbc(pts, "CompanyID", p.vat_id)               # BT-31 / BT-48 (USt-IdNr.)
        _cbc(_cac(pts, "TaxScheme"), "ID", "VAT")
    if p.tax_number:
        pts = _cac(party, "PartyTaxScheme")
        _cbc(pts, "CompanyID", p.tax_number)           # BT-32 (Steuernummer)
        _cbc(_cac(pts, "TaxScheme"), "ID", "FC")       # FC = tax number, not VAT
    _cbc(_cac(party, "PartyLegalEntity"), "RegistrationName", p.name)  # BT-27 / BT-44
    return party


def build_ubl(inv: Invoice) -> bytes:
    cur = inv.currency
    root = etree.Element(f"{{{NS['ubl']}}}Invoice",
                         nsmap={None: NS["ubl"], "cac": NS["cac"], "cbc": NS["cbc"]})

    _cbc(root, "CustomizationID", CUSTOMIZATION_ID)    # BT-24
    _cbc(root, "ProfileID", PROFILE_ID)                # BT-23
    _cbc(root, "ID", inv.number)                       # BT-1
    _cbc(root, "IssueDate", inv.issue_date.isoformat())  # BT-2
    if inv.due_date:
        _cbc(root, "DueDate", inv.due_date.isoformat())  # BT-9
    _cbc(root, "InvoiceTypeCode", inv.type_code)       # BT-3
    _cbc(root, "DocumentCurrencyCode", cur)            # BT-5
    _cbc(root, "BuyerReference", inv.buyer_reference)  # BT-10

    seller = _party(_cac(root, "AccountingSupplierParty"), inv.seller)
    contact = _cac(seller, "Contact")                  # BG-6
    _cbc(contact, "Name", inv.seller.contact.name)
    _cbc(contact, "Telephone", inv.seller.contact.phone)
    _cbc(contact, "ElectronicMail", inv.seller.contact.email)

    _party(_cac(root, "AccountingCustomerParty"), inv.buyer)

    if inv.delivery_date:                              # UBL order: after buyer, before payment
        _cbc(_cac(root, "Delivery"), "ActualDeliveryDate", inv.delivery_date.isoformat())  # BT-72

    pm = _cac(root, "PaymentMeans")
    _cbc(pm, "PaymentMeansCode", inv.payment_means_code)  # BT-81
    if inv.iban:
        _cbc(_cac(pm, "PayeeFinancialAccount"), "ID", inv.iban)  # BT-84
    if inv.payment_terms:
        _cbc(_cac(root, "PaymentTerms"), "Note", inv.payment_terms)  # BT-20

    tax_total = _cac(root, "TaxTotal")
    _amount(tax_total, "TaxAmount", inv.totals.total_vat, cur)  # BT-110
    for v in inv.vat_breakdown:                        # BG-23
        sub = _cac(tax_total, "TaxSubtotal")
        _amount(sub, "TaxableAmount", v.taxable_amount, cur)
        _amount(sub, "TaxAmount", v.tax_amount, cur)
        cat = _cac(sub, "TaxCategory")
        _cbc(cat, "ID", v.category)
        _cbc(cat, "Percent", _num(v.rate))
        _cbc(_cac(cat, "TaxScheme"), "ID", "VAT")

    totals = _cac(root, "LegalMonetaryTotal")          # BG-22
    _amount(totals, "LineExtensionAmount", inv.totals.sum_line_net, cur)
    _amount(totals, "TaxExclusiveAmount", inv.totals.total_without_vat, cur)
    _amount(totals, "TaxInclusiveAmount", inv.totals.total_with_vat, cur)
    _amount(totals, "PayableAmount", inv.totals.amount_due, cur)

    for line in inv.lines:                             # BG-25
        il = _cac(root, "InvoiceLine")
        _cbc(il, "ID", line.line_id)
        _cbc(il, "InvoicedQuantity", _num(line.quantity), unitCode=line.unit_code)
        _amount(il, "LineExtensionAmount", line.line_net_amount, cur)
        item = _cac(il, "Item")
        _cbc(item, "Name", line.item_name)
        ctc = _cac(item, "ClassifiedTaxCategory")
        _cbc(ctc, "ID", line.vat_category)
        _cbc(ctc, "Percent", _num(line.vat_rate))
        _cbc(_cac(ctc, "TaxScheme"), "ID", "VAT")
        _amount(_cac(il, "Price"), "PriceAmount", line.net_price, cur)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)