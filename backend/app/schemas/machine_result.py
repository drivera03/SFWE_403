from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class FailureUser(BaseModel):
    id: int
    name: str | None = None


class MachineResultFailureResponse(BaseModel):
    id: int
    reason: Literal["unmatched", "duplicate"]
    message: str
    barcode: str
    test_name: str | None = None
    result_numeric: float | None = None
    result_text: str | None = None
    units: str | None = None
    raw_line: str | None = None
    matched_test_id: int | None = None
    matched_test_name: str | None = None
    matched_patient_id: int | None = None
    import_batch_id: str | None = None
    imported_by: FailureUser | None = None
    created_at: datetime | None = None
    resolved_at: datetime | None = None
    resolved_by: FailureUser | None = None
    resolution_note: str | None = None


class FailureCounts(BaseModel):
    open: int
    open_unmatched: int
    open_duplicate: int
    resolved: int


class ResolveFailureRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
