from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.activity_logger import log_activity
from app.database import get_db
from app.dependencies import get_current_user
from app.models.notification import Notification
from app.models.tests import Test
from app.models.user import User
from app.schemas.notification import NotificationResponse

# Every signed-in user can read and dismiss only their own notifications.
router = APIRouter(prefix="/notifications", tags=["notifications"])

CRITICAL_NOTIFICATION_DISMISSED = "critical_notification_dismissed"


def _patient_name(test: Test) -> str | None:
    patient = test.patient
    if patient is None:
        return None
    full = " ".join(part for part in (patient.first_name, patient.last_name) if part)
    return patient.name or full or None


def _to_response(notification: Notification) -> NotificationResponse:
    test = notification.test
    return NotificationResponse(
        id=notification.id,
        type=notification.type,
        message=notification.message,
        created_at=notification.created_at,
        test_id=test.id,
        patient_id=test.patient_id,
        patient_name=_patient_name(test),
        test_name=test.test_name,
        result_numeric=float(test.result_numeric) if test.result_numeric is not None else None,
        result_text=test.result_text,
        units=test.units,
    )


@router.get("", response_model=list[NotificationResponse])
def list_my_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Open notifications for the signed-in user, newest first.

    Notifications whose test is no longer critical are left out.
    """
    notifications = (
        db.query(Notification)
        .join(Notification.test)
        .options(joinedload(Notification.test).joinedload(Test.patient))
        .filter(
            Notification.user_id == current_user.id,
            Notification.dismissed_at.is_(None),
            Test.is_critical.is_(True),
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )
    return [_to_response(n) for n in notifications]


@router.post("/{notification_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Dismiss one of the signed-in user's notifications. Dismissing twice is harmless."""
    notification = db.get(Notification, notification_id)
    # Someone else's notification is reported as missing rather than forbidden.
    if notification is None or notification.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    if notification.dismissed_at is None:
        notification.dismissed_at = datetime.now(timezone.utc)
        log_activity(
            db=db,
            action=CRITICAL_NOTIFICATION_DISMISSED,
            user_id=current_user.id,
            resource_type="test",
            resource_id=str(notification.test_id),
            details={"notification_id": notification.id, "message": notification.message},
            commit=False,
        )
        db.commit()
    return None
