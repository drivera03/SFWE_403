"""Stage analyzer uploads for subsequent matching and processing."""
import math
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import LAB_STAFF_ROLES, require_role
from app.hl7_parser import parse_hl7_lite
from app.models.machine_result_raw import MachineResultRaw
from app.models.user import User
from app.schemas.machine_result_raw import UnmatchedMachineResultsResponse

router = APIRouter(prefix="/machine-results", tags=["machine-results"])
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


@router.post("/ingest", status_code=201)
def ingest_machine_results(
    file: Annotated[UploadFile, File()],
    source: Annotated[str, Form(min_length=1, max_length=200)] = "hl7_analyzer",
    message_id: Annotated[str | None, Form(max_length=200)] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Validate HL7-lite text and store one pending row per uploaded file."""
    if not source.strip():
        raise HTTPException(422, "Source must not be blank.")
    try:
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        file.file.close()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds the 5 MiB upload limit.")
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "File must contain UTF-8 text.") from None
    if not content.strip() or "\x00" in content:
        raise HTTPException(422, "File must contain non-empty analyzer text.")
    records = parse_hl7_lite(content)
    if not records or any(
        not record.barcode.strip()
        or (record.result_numeric is None and not record.result_text)
        or (record.result_numeric is not None and not math.isfinite(record.result_numeric))
        for record in records
    ):
        raise HTTPException(422, "File must contain HL7-lite records with barcodes and valid results.")

    row = MachineResultRaw(
        source=source.strip(), message_id=message_id,
        raw_payload=content, status="pending",
    )
    try:
        db.add(row)
        db.flush()
        response = {
            "id": row.id,
            "status": row.status,
            "record_count": len(records),
            "records": [record.to_dict() for record in records],
        }
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Unable to stage machine results.") from None
    return response


@router.get("/unmatched", response_model=UnmatchedMachineResultsResponse)
def list_unmatched_machine_results(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """List pending staging uploads, oldest first, without changing their status.

    Staging is currently per file. Pending means awaiting matching/processing;
    it does not mean a search for a matching test has already been attempted.
    """
    query = db.query(MachineResultRaw).filter(MachineResultRaw.status == "pending")
    total = query.count()
    items = (
        query.order_by(MachineResultRaw.received_at.asc(), MachineResultRaw.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "limit": limit, "offset": offset, "items": items}
