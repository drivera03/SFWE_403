"""Notify lab technicians about critical results.

When a test is newly flagged critical, every active technician gets an open
notification. When the flag is cleared (for example a corrected result), any
open notifications for that test are closed, since there is nothing left to act on.

Like the activity-log hooks, these only add to the caller's session; the caller commits.
"""

from datetime import datetime, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.notification import CRITICAL_RESULT, Notification
from app.models.tests import Test
from app.models.user import User

# Roles that receive critical-result notifications.
CRITICAL_RESULT_RECIPIENT_ROLES = ("technician", "lab_technician")


def _recipients(db: Session) -> list[User]:
    return (
        db.query(User)
        .filter(User.role.in_(CRITICAL_RESULT_RECIPIENT_ROLES))
        .filter(or_(User.is_locked.is_(False), User.is_locked.is_(None)))
        .order_by(User.id)
        .all()
    )


def notify_critical_result(db: Session, test: Test, reason: str | None = None) -> list[Notification]:
    """Open a critical-result notification for each technician who has no open one for this test."""
    already_notified = {
        user_id
        for (user_id,) in db.query(Notification.user_id).filter(
            Notification.test_id == test.id,
            Notification.type == CRITICAL_RESULT,
            Notification.dismissed_at.is_(None),
        )
    }
    message = reason or f"{test.test_name} result is critical."
    created = [
        Notification(user_id=user.id, test_id=test.id, type=CRITICAL_RESULT, message=message[:500])
        for user in _recipients(db)
        if user.id not in already_notified
    ]
    db.add_all(created)
    db.flush()
    return created


def resolve_critical_result(db: Session, test: Test) -> int:
    """Close open critical-result notifications for a test that is no longer critical."""
    return (
        db.query(Notification)
        .filter(
            Notification.test_id == test.id,
            Notification.type == CRITICAL_RESULT,
            Notification.dismissed_at.is_(None),
        )
        .update({Notification.dismissed_at: datetime.now(timezone.utc)}, synchronize_session=False)
    )
