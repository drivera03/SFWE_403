from fastapi import APIRouter, Depends, Query

from app.dependencies import require_role
from app.models.activity_log import ActivityLog
from app.routers.activity_logs import activity_log_items, filtered_activity_logs
from app.schemas.activity_log import AuditLogPage

router = APIRouter(
    prefix="/audit-log", tags=["audit-log"],
    dependencies=[Depends(require_role("lab_manager"))],
)


@router.get("", response_model=AuditLogPage)
def list_audit_log(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    query=Depends(filtered_activity_logs),
):
    """Return filtered audit entries newest first, with total before pagination."""
    total = query.count()
    rows = (
        query.order_by(ActivityLog.timestamp.desc(), ActivityLog.id.desc())
        .offset(offset).limit(limit).all()
    )
    return AuditLogPage(total=total, limit=limit, offset=offset, items=activity_log_items(rows))
