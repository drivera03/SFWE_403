"""Schemas for point-of-sale purchases and receipts (SXFT5-205 to SXFT5-209)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# SXFT5-207: the only payment types the lab accepts.
PAYMENT_TYPES = ("cash", "debit_card", "credit_card")
PaymentType = Literal["cash", "debit_card", "credit_card"]


class PurchaseItem(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    amount: float = Field(ge=0.0)
    test_id: int | None = None


class PurchaseCreate(BaseModel):
    patient_id: int | None = None
    payment_method: PaymentType
    items: list[PurchaseItem] = Field(min_length=1)
    total: float | None = None
    notes: str | None = None
    # SXFT5-208: the customer must confirm and sign for every purchase.
    signature_confirmed: bool
    signature_name: str = Field(min_length=1, max_length=200)

    @field_validator("payment_method", mode="before")
    @classmethod
    def normalize_payment_method(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("signature_name")
    @classmethod
    def signature_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Signature name is required")
        return value


class ReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_number: str
    patient_id: int | None = None
    patient_name: str | None = None
    cashier_id: int
    cashier_name: str | None = None
    total: float
    payment_method: str
    status: str
    items: list[dict]
    notes: str | None = None
    signature_confirmed: bool = False
    signature_name: str | None = None
    signed_at: datetime | None = None
    created_at: datetime
    formatted_receipt: str