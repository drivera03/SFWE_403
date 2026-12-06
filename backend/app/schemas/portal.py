"""Patient-facing views of lab data. Only fields that are safe to show a patient."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.models.tests import ResultStatus, SampleType


class PortalProfile(BaseModel):
    id: int
    first_name: str | None = None
    last_name: str | None = None
    name: str | None = None
    date_of_birth: date | None = None


class PortalResult(BaseModel):
    id: int
    report_id: str
    test_name: str
    sample_type: SampleType
    collection_datetime: datetime
    results_received_datetime: datetime | None = None
    status: ResultStatus
    physician_name: str | None = None

    # True once a pathologist has validated the result. Until then the value
    # fields below are withheld.
    released: bool

    result_numeric: float | None = None
    result_text: str | None = None
    units: str | None = None
    reference_range_low: float | None = None
    reference_range_high: float | None = None
    reference_range_text: str | None = None
    flag: Literal["high", "low", "normal"] | None = None
    is_critical: bool = False
