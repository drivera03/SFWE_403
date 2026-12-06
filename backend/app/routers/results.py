"""Release validated results; email delivery is a recorded stub only."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.activity_logger import log_activity
from app.database import get_db
from app.dependencies import require_role
from app.models.tests import ResultStatus, Test
from app.models.user import User
from app.schemas.result_delivery import ResultDeliveryResponse
from app.schemas.patient_result import PatientResult, PatientResultsPage

router = APIRouter(prefix="/results", tags=["results"])


@router.get("/mine", response_model=PatientResultsPage)
def my_results(
    response: Response,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("patient")),
):
    """Read only released, validated results linked to the authenticated account."""
    response.headers["Cache-Control"] = "no-store"
    # Read the persisted mapping; never trust a client-supplied patient ID or email.
    account = db.get(User, current_user.id)
    if account is None or account.patient_id is None:
        raise HTTPException(403, "Patient account is not linked to a patient record")
    query = db.query(Test).filter(
        Test.patient_id == account.patient_id,
        Test.portal_available.is_(True),
        Test.status == ResultStatus.VALIDATED,
        Test.delivered_at.is_not(None),
    )
    total = query.count()
    rows = query.order_by(Test.delivered_at.desc(), Test.id.desc()).offset(offset).limit(limit).all()
    return PatientResultsPage(
        total=total, limit=limit, offset=offset,
        items=[PatientResult.model_validate(row) for row in rows],
    )


@router.post("/{id}/deliver", response_model=ResultDeliveryResponse)
def deliver_result(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("lab_manager", "pathologist")),
):
    """Mark a validated result available for future portal access. No email is sent."""
    try:
        # Serialize repeated requests for the same result on PostgreSQL.
        result = db.query(Test).filter(Test.id == id).with_for_update().first()
        if result is None:
            raise HTTPException(404, "Result not found")
        if result.status != ResultStatus.VALIDATED:
            raise HTTPException(409, "Only validated results may be delivered")
        if result.result_numeric is None and not (result.result_text or "").strip():
            raise HTTPException(409, "A result value is required before delivery")

        already_delivered = result.portal_available
        if not already_delivered:
            result.portal_available = True
            result.delivered_at = datetime.now(timezone.utc)
            result.delivered_by_id = current_user.id
            # This records what the email integration would do, never a successful send.
            result.delivery_email_status = (
                "stubbed" if result.patient and (result.patient.email or "").strip()
                else "skipped_no_email"
            )
            log_activity(
                db, "result_delivered", current_user.id, "test", str(result.id),
                details={"portal_available": True, "email_status": result.delivery_email_status},
                commit=False,
            )
        response = ResultDeliveryResponse(
            result_id=result.id, portal_available=result.portal_available,
            delivered_at=result.delivered_at, delivered_by_id=result.delivered_by_id,
            email_status=result.delivery_email_status, already_delivered=already_delivered,
        )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise
