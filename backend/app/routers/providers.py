"""Provider (physician) portal: view the provider's own patients and their tests.

A provider's patients are the patients they have ordered at least one test for.
For those patients the provider sees every test, including ones another
physician ordered, so they get the patient's full lab history. Any other
patient, or any other patient's test, is reported as not found.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import PROVIDER_ROLES, require_role
from app.models.patient import Patient
from app.models.tests import Physician, ResultStatus, Test
from app.models.user import User
from app.schemas.patient import PatientResponse
from app.schemas.test import TestResponse

router = APIRouter(
    prefix="/providers",
    tags=["providers"],
    dependencies=[Depends(require_role(*PROVIDER_ROLES))],
)


def get_current_physician(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*PROVIDER_ROLES)),
) -> Physician:
    """The physician record linked to the logged-in provider account."""
    physician = db.query(Physician).filter(Physician.user_id == current_user.id).first()
    if physician is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No physician profile is linked to this account",
        )
    return physician


def my_patient_ids(db: Session, physician: Physician):
    """Subquery of the IDs of patients this physician has ordered tests for."""
    return (
        db.query(Test.patient_id)
        .filter(Test.physician_id == physician.id)
        .distinct()
        .scalar_subquery()
    )


def ensure_my_patient(db: Session, physician: Physician, patient_id: int) -> None:
    is_mine = (
        db.query(Test.id)
        .filter(Test.physician_id == physician.id, Test.patient_id == patient_id)
        .first()
    )
    if is_mine is None:
        # 404 rather than 403 so other patients' IDs are not revealed.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found among your patients",
        )


def my_tests_query(db: Session, physician: Physician):
    return (
        db.query(Test)
        .options(selectinload(Test.physician), selectinload(Test.instrument))
        .filter(Test.patient_id.in_(my_patient_ids(db, physician)))
    )


@router.get("/me/patients", response_model=list[PatientResponse])
def list_my_patients(
    db: Session = Depends(get_db),
    physician: Physician = Depends(get_current_physician),
):
    """The provider's patients, by last name."""
    return (
        db.query(Patient)
        .filter(Patient.id.in_(my_patient_ids(db, physician)))
        .order_by(Patient.last_name, Patient.first_name, Patient.id)
        .all()
    )


@router.get("/me/patients/{patient_id}", response_model=PatientResponse)
def get_my_patient(
    patient_id: int,
    db: Session = Depends(get_db),
    physician: Physician = Depends(get_current_physician),
):
    """One of the provider's patients."""
    ensure_my_patient(db, physician, patient_id)
    return db.get(Patient, patient_id)


@router.get("/me/tests", response_model=list[TestResponse])
def list_my_patients_tests(
    patient_id: int | None = Query(None, description="Only this patient's tests"),
    status_filter: ResultStatus | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    physician: Physician = Depends(get_current_physician),
):
    """Tests and exams for the provider's patients, newest collection first."""
    query = my_tests_query(db, physician)
    if patient_id is not None:
        ensure_my_patient(db, physician, patient_id)
        query = query.filter(Test.patient_id == patient_id)
    if status_filter is not None:
        query = query.filter(Test.status == status_filter)

    return query.order_by(Test.collection_datetime.desc(), Test.id.desc()).all()


@router.get("/me/tests/{test_id}", response_model=TestResponse)
def get_my_patients_test(
    test_id: int,
    db: Session = Depends(get_db),
    physician: Physician = Depends(get_current_physician),
):
    """One test for one of the provider's patients."""
    test = my_tests_query(db, physician).filter(Test.id == test_id).first()
    if test is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
    return test
