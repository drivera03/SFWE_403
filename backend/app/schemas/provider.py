"""Healthcare-provider views of lab data: all tests for a physician's patients."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.models.tests import ResultStatus, SampleType

# "final": validated by a pathologist. "preliminary": instrument result not yet
# validated. "pending": no result yet.
ReportStatus = Literal["final", "preliminary", "pending"]


class ProviderPatientSummary(BaseModel):
    id: int
    name: str | None = None
    date_of_birth: date | None = None
    sex: str | None = None


class ProviderProfile(BaseModel):
    id: int
    name: str
    total_tests: int
    final_count: int
    preliminary_count: int
    pending_count: int
    abnormal_count: int
    critical_count: int
    patient_count: int


class ProviderPatient(ProviderPatientSummary):
    test_count: int
    pending_count: int
    abnormal_count: int
    critical_count: int
    last_collected: datetime | None = None


class ProviderTest(BaseModel):
    id: int
    report_id: str
    sample_id: str
    test_name: str
    sample_type: SampleType
    collection_datetime: datetime
    results_received_datetime: datetime | None = None
    status: ResultStatus
    report_status: ReportStatus
    # True when a value is available to the provider (preliminary or final).
    released: bool

    patient: ProviderPatientSummary
    physician_name: str | None = None
    # False when another physician ordered this test for one of my patients.
    ordered_by_me: bool = True
    instrument_name: str | None = None

    result_numeric: float | None = None
    result_text: str | None = None
    units: str | None = None
    reference_range_low: float | None = None
    reference_range_high: float | None = None
    reference_range_text: str | None = None
    flag: Literal["high", "low", "normal"] | None = None
    is_critical: bool = False
    critical_reason: str | None = None
