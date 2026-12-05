"""Patient portal: a signed-in patient can view only their own record and tests.

The patient is identified solely by the account they are signed in with
(Patient.user_id). No endpoint here takes a patient ID, so there is no way to
ask for someone else's record.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import PATIENT_ROLES, require_role
from app.models.patient import Patient
from app.models.tests import Test
from app.models.user import User
from app.schemas.patient import PatientResponse
from app.schemas.test import PatientPortalTestResponse

router = APIRouter(
    prefix="/patient-portal",
    tags=["patient-portal"],
    dependencies=[Depends(require_role(*PATIENT_ROLES))],
)


def get_current_patient(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*PATIENT_ROLES)),
) -> Patient:
    """The patient record linked to the signed-in patient account."""
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No patient record is linked to this account",
        )
    return patient


def my_tests_query(db: Session, patient: Patient):
    return (
        db.query(Test)
        .options(selectinload(Test.physician))
        .filter(Test.patient_id == patient.id)
    )


@router.get("/me", response_model=PatientResponse)
def get_my_record(patient: Patient = Depends(get_current_patient)):
    """The signed-in patient's own demographics and insurance details."""
    return patient


@router.get("/me/tests", response_model=list[PatientPortalTestResponse])
def list_my_tests(
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
):
    """The signed-in patient's tests, newest collection first."""
    tests = my_tests_query(db, patient).order_by(
        Test.collection_datetime.desc(), Test.id.desc()
    ).all()
    return [PatientPortalTestResponse.from_test(t) for t in tests]


@router.get("/me/tests/{test_id}", response_model=PatientPortalTestResponse)
def get_my_test(
    test_id: int,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
):
    """One of the signed-in patient's tests. Anyone else's test is reported as not found."""
    test = my_tests_query(db, patient).filter(Test.id == test_id).first()
    if test is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
    return PatientPortalTestResponse.from_test(test)
