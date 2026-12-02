from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.activity_logger import log_activity
from app.database import get_db
from app.dependencies import LAB_STAFF_ROLES, require_role
from app.models.machine_result import DUPLICATE, UNMATCHED, MachineResultFailure
from app.models.user import User
from app.schemas.machine_result import (
    FailureCounts,
    FailureUser,
    MachineResultFailureResponse,
    ResolveFailureRequest,
)

# Laboratory staff review analyzer results that could not be applied to a test.
router = APIRouter(
    prefix="/machine-results",
    tags=["machine-results"],
    dependencies=[Depends(require_role(*LAB_STAFF_ROLES))],
)

MACHINE_RESULT_RESOLVED = "machine_result_resolved"


def _user(user: User | None) -> FailureUser | None:
    if user is None:
        return None
    return FailureUser(id=user.id, name=user.username or user.email)


def _to_response(failure: MachineResultFailure) -> MachineResultFailureResponse:
    test = failure.matched_test
    return MachineResultFailureResponse(
        id=failure.id,
        reason=failure.reason,
        message=failure.message,
        barcode=failure.barcode,
        test_name=failure.test_name,
        result_numeric=float(failure.result_numeric) if failure.result_numeric is not None else None,
        result_text=failure.result_text,
        units=failure.units,
        raw_line=failure.raw_line,
        matched_test_id=failure.matched_test_id,
        matched_test_name=test.test_name if test else None,
        matched_patient_id=test.patient_id if test else None,
        import_batch_id=failure.import_batch_id,
        imported_by=_user(failure.imported_by),
        created_at=failure.created_at,
        resolved_at=failure.resolved_at,
        resolved_by=_user(failure.resolved_by),
        resolution_note=failure.resolution_note,
    )


@router.get("/failures", response_model=list[MachineResultFailureResponse])
def list_failures(
    state: Literal["open", "resolved", "all"] = Query("open", alias="status"),
    reason: Literal["unmatched", "duplicate"] | None = None,
    db: Session = Depends(get_db),
):
    """Analyzer results that could not be applied, newest first."""
    query = db.query(MachineResultFailure).options(
        joinedload(MachineResultFailure.matched_test),
        joinedload(MachineResultFailure.imported_by),
        joinedload(MachineResultFailure.resolved_by),
    )
    if state == "open":
        query = query.filter(MachineResultFailure.resolved_at.is_(None))
    elif state == "resolved":
        query = query.filter(MachineResultFailure.resolved_at.is_not(None))
    if reason:
        query = query.filter(MachineResultFailure.reason == reason)
    failures = query.order_by(MachineResultFailure.created_at.desc(), MachineResultFailure.id.desc()).all()
    return [_to_response(f) for f in failures]


@router.get("/failures/counts", response_model=FailureCounts)
def failure_counts(db: Session = Depends(get_db)):
    """Open and resolved totals, for the navbar badge and page header."""
    is_open = MachineResultFailure.resolved_at.is_(None)
    rows = (
        db.query(MachineResultFailure.reason, is_open, func.count(MachineResultFailure.id))
        .group_by(MachineResultFailure.reason, is_open)
        .all()
    )
    open_by_reason = {UNMATCHED: 0, DUPLICATE: 0}
    resolved = 0
    for reason, is_open, count in rows:
        if is_open:
            open_by_reason[reason] = open_by_reason.get(reason, 0) + count
        else:
            resolved += count
    return FailureCounts(
        open=sum(open_by_reason.values()),
        open_unmatched=open_by_reason[UNMATCHED],
        open_duplicate=open_by_reason[DUPLICATE],
        resolved=resolved,
    )


@router.post("/failures/{failure_id}/resolve", response_model=MachineResultFailureResponse)
def resolve_failure(
    failure_id: int,
    body: ResolveFailureRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Mark a failed analyzer result as handled, with an optional note."""
    failure = db.get(MachineResultFailure, failure_id)
    if failure is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Machine result not found")
    if failure.resolved_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This result is already resolved")

    note = (body.note or "").strip() if body else ""
    failure.resolved_at = datetime.now(timezone.utc)
    failure.resolved_by_id = current_user.id
    failure.resolution_note = note or None
    log_activity(
        db=db,
        action=MACHINE_RESULT_RESOLVED,
        user_id=current_user.id,
        resource_type="machine_result",
        resource_id=str(failure.id),
        details={
            "reason": failure.reason,
            "barcode": failure.barcode,
            "test_name": failure.test_name,
            "note": failure.resolution_note,
        },
        commit=False,
    )
    db.commit()
    db.refresh(failure)
    return _to_response(failure)
