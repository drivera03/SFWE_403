"""Patient-facing result fields; excludes internal notes, staff IDs and billing."""
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.tests import ResultStatus, SampleType


class PatientResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_id: str
    test_name: str
    sample_type: SampleType
    collection_datetime: datetime
    result_numeric: Decimal | None
    result_text: str | None
    units: str | None
    reference_range_low: Decimal | None
    reference_range_high: Decimal | None
    reference_range_text: str | None
    status: ResultStatus
    is_critical: bool
    delivered_at: datetime

    @field_validator("collection_datetime", "delivered_at")
    @classmethod
    def assume_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class PatientResultsPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[PatientResult]
