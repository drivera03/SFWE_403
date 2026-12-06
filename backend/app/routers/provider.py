"""Provider (physician) test view: a physician sees all tests for their patients.

A physician's patients are the patients they have ordered at least one test
for. For those patients the physician sees every test, including tests another
physician ordered (marked with ordered_by_me = false), so they have the full lab
history. Tests for any other patient are never returned.

Physicians are external users (ConOps 6.1.3) and are kept out of the staff
/tests and /patients APIs. Unlike the patient portal, an ordering physician
also sees preliminary results (instrument result in, pathologist validation
still outstanding), labelled as such, so critical values reach them promptly.
"""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_role
from app.models.patient import Patient
from app.models.tests import Physician, ResultStatus, Test
from app.models.user import User
from app.routers.portal import as_float, result_flag
from app.schemas.provider import (
    ProviderPatient,
    ProviderPatientSummary,
    ProviderProfile,
    ProviderTest,
)

PHYSICIAN = "physician"

REPORT_STATUS = {
    ResultStatus.VALIDATED: "final",
    ResultStatus.COMPLETED: "preliminary",
    ResultStatus.PENDING: "pending",
}

router = APIRouter(
    prefix="/provider",
    tags=["provider"],
    dependencies=[Depends(require_role(PHYSICIAN))],
)


def get_linked_physician(
    current_user: User = Depends(require_role(PHYSICIAN)),
    db: Session = Depends(get_db),
) -> Physician:
    physician_id = getattr(current_user, "physician_id", None)
    physician = db.get(Physician, physician_id) if physician_id is not None else None
    if physician is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No physician record is linked to this account")
    return physician


def patient_summary(patient: Patient | None, patient_id: int) -> ProviderPatientSummary:
    if patient is None:
        return ProviderPatientSummary(id=patient_id)
    name = patient.name or " ".join(p for p in (patient.first_name, patient.last_name) if p) or None
    return ProviderPatientSummary(
        id=patient.id, name=name, date_of_birth=patient.date_of_birth, sex=patient.sex
    )


def to_provider_test(test: Test, physician: Physician) -> ProviderTest:
    report_status = REPORT_STATUS.get(test.status, "pending")
    released = report_status != "pending"
    low = as_float(test.reference_range_low)
    high = as_float(test.reference_range_high)
    value = as_float(test.result_numeric) if released else None
    critical = bool(test.is_critical) if released else False
    return ProviderTest(
        id=test.id,
        report_id=test.report_id,
        sample_id=test.sample_id,
        test_name=test.test_name,
        sample_type=test.sample_type,
        collection_datetime=test.collection_datetime,
        results_received_datetime=test.results_received_datetime if released else None,
        status=test.status,
        report_status=report_status,
        released=released,
        patient=patient_summary(test.patient, test.patient_id),
        physician_name=test.physician.name if test.physician else None,
        ordered_by_me=test.physician_id == physician.id,
        instrument_name=test.instrument.name if test.instrument else None,
        result_numeric=value,
        result_text=test.result_text if released else None,
        units=test.units,
        reference_range_low=low,
        reference_range_high=high,
        reference_range_text=test.reference_range_text,
        flag=result_flag(value, low, high) if released else None,
        is_critical=critical,
        critical_reason=test.critical_reason if critical else None,
    )


def my_patient_ids(db: Session, physician: Physician):
    """Subquery: IDs of patients this physician has ordered at least one test for."""
    return (
        db.query(Test.patient_id)
        .filter(Test.physician_id == physician.id)
        .distinct()
        .scalar_subquery()
    )


def patient_tests(db: Session, physician: Physician):
    """Every test, from any ordering physician, for this physician's patients."""
    return (
        db.query(Test)
        .options(
            selectinload(Test.patient),
            selectinload(Test.physician),
            selectinload(Test.instrument),
        )
        .filter(Test.patient_id.in_(my_patient_ids(db, physician)))
    )


def is_abnormal(t: ProviderTest) -> bool:
    return t.flag in ("high", "low")


@router.get("/me", response_model=ProviderProfile)
def provider_profile(physician: Physician = Depends(get_linked_physician), db: Session = Depends(get_db)):
    tests = [to_provider_test(t, physician) for t in patient_tests(db, physician).all()]
    return ProviderProfile(
        id=physician.id,
        name=physician.name,
        total_tests=len(tests),
        final_count=sum(t.report_status == "final" for t in tests),
        preliminary_count=sum(t.report_status == "preliminary" for t in tests),
        pending_count=sum(t.report_status == "pending" for t in tests),
        abnormal_count=sum(is_abnormal(t) for t in tests),
        critical_count=sum(t.is_critical for t in tests),
        patient_count=len({t.patient.id for t in tests}),
    )


@router.get("/patients", response_model=list[ProviderPatient])
def provider_patients(physician: Physician = Depends(get_linked_physician), db: Session = Depends(get_db)):
    """Patients with at least one test ordered by this physician, with counts over all their tests."""
    by_patient: dict[int, list[ProviderTest]] = defaultdict(list)
    for t in patient_tests(db, physician).all():
        pt = to_provider_test(t, physician)
        by_patient[pt.patient.id].append(pt)

    rows = [
        ProviderPatient(
            **tests[0].patient.model_dump(),
            test_count=len(tests),
            pending_count=sum(t.report_status == "pending" for t in tests),
            abnormal_count=sum(is_abnormal(t) for t in tests),
            critical_count=sum(t.is_critical for t in tests),
            last_collected=max(t.collection_datetime for t in tests),
        )
        for tests in by_patient.values()
    ]
    # Patients with critical results first, then most recent activity.
    rows.sort(key=lambda p: (p.critical_count == 0, -p.last_collected.timestamp()))
    return rows


@router.get("/tests", response_model=list[ProviderTest])
def provider_tests(
    patient_id: int | None = Query(None),
    physician: Physician = Depends(get_linked_physician),
    db: Session = Depends(get_db),
):
    query = patient_tests(db, physician)
    if patient_id is not None:
        query = query.filter(Test.patient_id == patient_id)
    tests = query.order_by(Test.collection_datetime.desc(), Test.id.desc()).all()
    return [to_provider_test(t, physician) for t in tests]


@router.get("/tests/{test_id}", response_model=ProviderTest)
def provider_test(test_id: int, physician: Physician = Depends(get_linked_physician), db: Session = Depends(get_db)):
    # A test for someone who is not this physician's patient is reported as not found.
    test = patient_tests(db, physician).filter(Test.id == test_id).first()
    if test is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Test not found")
    return to_provider_test(test, physician)
