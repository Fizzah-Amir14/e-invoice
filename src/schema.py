"""EN 16931 / XRechnung invoice schema (v1 scope, see docs/fields.md)."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]
Text = Annotated[str, Field(min_length=1)]          # required text: never empty
VatCategory = Literal["S", "Z", "E", "AE"]


def r2(x: Decimal) -> Decimal:
    """Round to cents the way invoices do (half up)."""
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Address(BaseModel):
    street: str | None = None                       # BT-35 / BT-50
    city: Text                                      # BT-37 / BT-52
    post_code: str = Field(pattern=r"^\d{5}$")      # BT-38 / BT-53 (German PLZ, v1)
    country_code: str = Field("DE", pattern=r"^[A-Z]{2}$")  # BT-40 / BT-55


class Contact(BaseModel):
    name: Text                                      # BT-41
    phone: Text                                     # BT-42
    email: Text                                     # BT-43


class Party(BaseModel):
    name: Text                                      # BT-27 / BT-44
    vat_id: str | None = Field(None, pattern=r"^DE\d{9}$")  # BT-31 / BT-48 (USt-IdNr.)
    tax_number: str | None = Field(None, pattern=r"^\d{2,3}/\d{3,4}/\d{4,5}$")  # BT-32 (Steuernummer)
    electronic_address: Text                        # BT-34 / BT-49
    address: Address


class Seller(Party):
    contact: Contact                                # BG-6


class InvoiceLine(BaseModel):                       # BG-25
    line_id: Text                                   # BT-126
    quantity: Decimal = Field(gt=0)                 # BT-129
    unit_code: Text = "H87"                         # BT-130
    net_price: Money                                # BT-146
    line_net_amount: Money                          # BT-131
    vat_category: VatCategory = "S"                 # BT-151
    vat_rate: Decimal                               # BT-152
    item_name: Text                                 # BT-153

    @model_validator(mode="after")
    def line_amount_matches(self) -> InvoiceLine:
        if r2(self.quantity * self.net_price) != self.line_net_amount:
            raise ValueError(
                f"line {self.line_id}: {self.quantity} x {self.net_price} "
                f"!= {self.line_net_amount}"
            )
        return self


class VatBreakdown(BaseModel):                      # BG-23
    category: VatCategory = "S"                     # BT-118
    rate: Decimal                                   # BT-119
    taxable_amount: Money                           # BT-116
    tax_amount: Money                               # BT-117

    @model_validator(mode="after")
    def tax_matches_rate(self) -> VatBreakdown:
        if r2(self.taxable_amount * self.rate / 100) != self.tax_amount:
            raise ValueError(f"VAT {self.rate}%: tax amount does not match")
        return self


class Totals(BaseModel):                            # BG-22
    sum_line_net: Money                             # BT-106
    total_without_vat: Money                        # BT-109
    total_vat: Money                                # BT-110
    total_with_vat: Money                           # BT-112
    amount_due: Money                               # BT-115


class Invoice(BaseModel):
    number: Text                                    # BT-1
    issue_date: date                                # BT-2
    type_code: Literal["380"] = "380"               # BT-3 (no credit notes in v1)
    currency: Literal["EUR"] = "EUR"                # BT-5
    due_date: date | None = None                    # BT-9
    delivery_date: date | None = None               # BT-72 (Leistungs-/Lieferdatum)
    buyer_reference: Text                           # BT-10 (B2B: order reference)
    payment_terms: str | None = None                # BT-20
    seller: Seller
    buyer: Party
    payment_means_code: Text = "58"                 # BT-81 (SEPA transfer)
    iban: str | None = None                         # BT-84
    lines: list[InvoiceLine] = Field(min_length=1)
    vat_breakdown: list[VatBreakdown] = Field(min_length=1)
    totals: Totals

    @field_validator("iban")
    @classmethod
    def iban_checksum(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.replace(" ", "").upper()
        rearranged = v[4:] + v[:4]
        digits = "".join(str(int(c, 36)) for c in rearranged)
        if int(digits) % 97 != 1:
            raise ValueError(f"invalid IBAN checksum: {v}")
        return v

    @model_validator(mode="after")
    def totals_consistent(self) -> Invoice:
        t = self.totals
        line_sum = sum((l.line_net_amount for l in self.lines), Decimal("0"))
        vat_sum = sum((v.tax_amount for v in self.vat_breakdown), Decimal("0"))
        checks = {
            "sum of lines != BT-106": line_sum == t.sum_line_net,
            "BT-109 != BT-106 (no allowances in v1)": t.total_without_vat == t.sum_line_net,
            "sum of VAT != BT-110": vat_sum == t.total_vat,
            "BT-112 != BT-109 + BT-110": t.total_with_vat == t.total_without_vat + t.total_vat,
        }
        failed = [msg for msg, ok in checks.items() if not ok]
        if failed:
            raise ValueError("; ".join(failed))
        if self.due_date and self.due_date < self.issue_date:
            raise ValueError("due date before issue date")
        return self