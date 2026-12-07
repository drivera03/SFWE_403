from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.test import TestResponse


class InventoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_name: str
    batch_number: str | None = None
    lot_number: str | None = None
    quantity: int
    expiration_date: date | None = None
    reorder_threshold: int
    machine_id: int | None = None


class InventoryReceiveRequest(BaseModel):
    item_id: int | None = None
    item_name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(gt=0, description="Quantity of supplies received")
    batch_number: str | None = Field(default=None, max_length=100)
    lot_number: str | None = Field(default=None, max_length=100)
    expiration_date: date | None = None
    reorder_threshold: int | None = Field(default=None, ge=0)
    machine_id: int | None = None



class LotLookupResponse(BaseModel):
    items: list[InventoryItemResponse]
    tests: list[TestResponse]


class SupplyCheck(BaseModel):
    item_name: str
    needed: int
    available: int
    ok: bool


class AvailabilityResponse(BaseModel):
    test_name: str
    available: bool
    supplies: list[SupplyCheck]

class SupplyOrderCreate(BaseModel):
    """Body for POST /inventory/orders (lab manager only, ConOps 6.4.3)."""

    item_name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(gt=0, le=100000)
    supplier: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    expected_date: date | None = None


class SupplyOrderReceive(BaseModel):
    """Body for POST /inventory/orders/{id}/receive: what actually arrived."""

    quantity: int | None = Field(default=None, gt=0, description="Defaults to the quantity ordered")
    lot_number: str | None = Field(default=None, max_length=100)
    batch_number: str | None = Field(default=None, max_length=100)
    expiration_date: date | None = None
    reorder_threshold: int | None = Field(default=None, ge=0)
    machine_id: int | None = None


class SupplyOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_name: str
    quantity: int
    supplier: str | None = None
    notes: str | None = None
    expected_date: date | None = None
    status: str
    ordered_by_id: int
    ordered_at: datetime | None = None
    received_by_id: int | None = None
    received_at: datetime | None = None
    received_quantity: int | None = None
    inventory_item_id: int | None = None
    cancelled_at: datetime | None = None


class InventoryUseRequest(BaseModel):
    """Body for POST /inventory/{id}/use: supplies used outside test intake (ConOps 6.4.5)."""

    quantity: int = Field(gt=0, le=100000)
    reason: str = Field(min_length=1, max_length=500, description="e.g. calibration, QC run, spillage")
