"""Project compliance exports; not an agency-specific CDC submission format."""
import csv
from datetime import date, datetime, time, timedelta, timezone
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import require_role
from app.models.tests import ResultStatus, Test

router = APIRouter(
    prefix="/reports", tags=["reports"],
    dependencies=[Depends(require_role("lab_manager"))],
)

COMPLIANCE_COLUMNS = (
    "report_id", "report_datetime", "patient_id", "patient_first_name",
    "patient_last_name", "patient_date_of_birth", "patient_sex",
    "sample_id", "sample_type", "collection_datetime", "test_name",
    "result_numeric", "result_text", "units", "reference_range_low",
    "reference_range_high", "reference_range_text", "status",
    "results_received_datetime", "is_critical", "ordering_physician",
)


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        # Legacy SQLite timestamps are naive; application timestamps represent UTC.
        return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        # Quote characters alone do not prevent spreadsheet formula execution.
        if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
            return "'" + value
    return value


@router.get(
    "/compliance", response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "CDC-style project CSV export"}},
)
def export_compliance(
    start_date: date | None = Query(None, description="Inclusive UTC report date"),
    end_date: date | None = Query(None, description="Inclusive UTC report date"),
    db: Session = Depends(get_db),
):
    """Export completed/validated results; no reportable-condition classification is inferred."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, "start_date must be on or before end_date")

    query = db.query(Test).options(joinedload(Test.patient), joinedload(Test.physician)).filter(
        Test.status.in_([ResultStatus.COMPLETED, ResultStatus.VALIDATED])
    )
    if start_date:
        query = query.filter(Test.report_datetime >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date and end_date != date.max:
        query = query.filter(Test.report_datetime < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc))

    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(COMPLIANCE_COLUMNS)
    for test in query.order_by(Test.report_datetime, Test.id).yield_per(500):
        patient = test.patient
        values = (
            test.report_id, test.report_datetime, test.patient_id,
            patient.first_name if patient else None,
            patient.last_name if patient else None,
            patient.date_of_birth if patient else None,
            patient.sex if patient else None,
            test.sample_id, test.sample_type.value, test.collection_datetime,
            test.test_name, test.result_numeric, test.result_text, test.units,
            test.reference_range_low, test.reference_range_high, test.reference_range_text,
            test.status.value, test.results_received_datetime, test.is_critical,
            test.physician.name if test.physician else None,
        )
        writer.writerow([csv_value(value) for value in values])

    return Response(
        content=output.getvalue(), media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="compliance-report.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
