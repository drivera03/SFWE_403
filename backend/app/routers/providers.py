"""Provider (physician) portal: view tests and exams for the provider's own patients.

A provider's patients are the patients they have ordered at least one test for.
For those patients the provider sees every test, including ones another
physician ordered, so they get the patient's full lab history. Tests for any
other patient are never returned.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import PROVIDER_ROLES, require_role
from app.models.tests import Physician, ResultStatus, Test
from app.models.user import User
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


@router.get("/me/tests", response_model=list[TestResponse])
def list_my_patients_tests(
    patient_id: int | None = Query(None, description="Only this patient's tests"),
    status_filter: ResultStatus | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    physician: Physician = Depends(get_current_physician),
):
    """Tests and exams for the provider's patients, newest collection first."""
    my_patient_ids = (
        db.query(Test.patient_id)
        .filter(Test.physician_id == physician.id)
        .distinct()
        .scalar_subquery()
    )

    if patient_id is not None:
        is_my_patient = (
            db.query(Test.id)
            .filter(Test.physician_id == physician.id, Test.patient_id == patient_id)
            .first()
        )
        if is_my_patient is None:
            # 404 rather than 403 so other patients' IDs are not revealed.
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient with ID {patient_id} not found among your patients",
            )

    query = (
        db.query(Test)
        .options(selectinload(Test.physician), selectinload(Test.instrument))
        .filter(Test.patient_id.in_(my_patient_ids))
    )
    if patient_id is not None:
        query = query.filter(Test.patient_id == patient_id)
    if status_filter is not None:
        query = query.filter(Test.status == status_filter)

    return query.order_by(Test.collection_datetime.desc(), Test.id.desc()).all()
