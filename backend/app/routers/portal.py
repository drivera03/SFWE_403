"""Patient results portal: a patient sees only their own tests.

Result values are released only after validation (ConOps: results are reviewed
before they reach the patient). Staff roles use /tests instead.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_role
from app.models.patient import Patient
from app.models.tests import ResultStatus, Test
from app.models.user import User
from app.schemas.portal import PortalProfile, PortalResult

PATIENT = "patient"

router = APIRouter(
    prefix="/portal",
    tags=["portal"],
    dependencies=[Depends(require_role(PATIENT))],
)


def get_linked_patient(
    current_user: User = Depends(require_role(PATIENT)),
    db: Session = Depends(get_db),
) -> Patient:
    patient_id = getattr(current_user, "patient_id", None)
    patient = db.get(Patient, patient_id) if patient_id is not None else None
    if patient is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No patient record is linked to this account")
    return patient


def as_float(value) -> float | None:
    return float(value) if value is not None else None


def result_flag(value: float | None, low: float | None, high: float | None) -> str | None:
    if value is None or (low is None and high is None):
        return None
    if low is not None and value < low:
        return "low"
    if high is not None and value > high:
        return "high"
    return "normal"


def to_portal_result(test: Test) -> PortalResult:
    released = test.status == ResultStatus.VALIDATED
    low = as_float(test.reference_range_low)
    high = as_float(test.reference_range_high)
    value = as_float(test.result_numeric) if released else None
    return PortalResult(
        id=test.id,
        report_id=test.report_id,
        test_name=test.test_name,
        sample_type=test.sample_type,
        collection_datetime=test.collection_datetime,
        results_received_datetime=test.results_received_datetime if released else None,
        status=test.status,
        physician_name=test.physician.name if test.physician else None,
        released=released,
        result_numeric=value,
        result_text=test.result_text if released else None,
        units=test.units,
        reference_range_low=low,
        reference_range_high=high,
        reference_range_text=test.reference_range_text,
        flag=result_flag(value, low, high) if released else None,
        is_critical=bool(test.is_critical) if released else False,
    )


def patient_tests(db: Session, patient: Patient):
    return (
        db.query(Test)
        .options(selectinload(Test.physician))
        .filter(Test.patient_id == patient.id)
    )


@router.get("/me", response_model=PortalProfile)
def portal_profile(patient: Patient = Depends(get_linked_patient)):
    return PortalProfile(
        id=patient.id,
        first_name=patient.first_name,
        last_name=patient.last_name,
        name=patient.name,
        date_of_birth=patient.date_of_birth,
    )


@router.get("/results", response_model=list[PortalResult])
def portal_results(patient: Patient = Depends(get_linked_patient), db: Session = Depends(get_db)):
    tests = (
        patient_tests(db, patient)
        .order_by(Test.collection_datetime.desc(), Test.id.desc())
        .all()
    )
    return [to_portal_result(t) for t in tests]


@router.get("/results/{test_id}", response_model=PortalResult)
def portal_result(test_id: int, patient: Patient = Depends(get_linked_patient), db: Session = Depends(get_db)):
    # Another patient's test is reported as not found, so its existence isn't revealed.
    test = patient_tests(db, patient).filter(Test.id == test_id).first()
    if test is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Result not found")
    return to_portal_result(test)
