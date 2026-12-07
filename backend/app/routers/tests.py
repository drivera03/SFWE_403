import json
from datetime import datetime, timezone

from app.models.activity_log import ActivityLog

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.exc import IntegrityError

from app.inventory import deduct_test_supplies

from app.activity_hooks import (
    RESULT_FIELDS,
    log_critical_change,
    log_result_changes,
    snapshot_result,
    specimen_log_fields,
)
from app.critical_notifications import notify_critical_result, resolve_critical_result
from app.critical_results import evaluate_critical
from app.machine_results import record_import_failures
from app.models.notification import Notification
from app.activity_logger import log_activity
from app.barcode import format_barcode_payload, generate_sample_barcode
from app.hl7_matcher import merge_hl7_results
from app.hl7_parser import parse_hl7_lite
from app.database import get_db
from app.dependencies import (
    LAB_STAFF_ROLES,
    RESULT_ENTRY_ROLES,
    RESULT_VALIDATION_ROLES,
    SPECIMEN_COLLECTOR,
    get_current_user,
    require_role,
)
from app.models.patient import Patient
from app.models.tests import Instrument, Physician, ResultStatus, Test
from app.models.user import User
from app.schemas.test import (
    BarcodeResponse,
    HL7ImportRequest,
    InstrumentResponse,
    PhysicianCreate,
    PhysicianResponse,
    TestCreate,
    TestResponse,
    TestUpdate,
)

# ConOps 6.3.1, 6.3.2, 6.3.5: all laboratory personnel may enter tests and view
# test tracking. External users (patients, physicians) are not allowed.
router = APIRouter(
    prefix="/tests",
    tags=["tests"],
    dependencies=[Depends(require_role(*LAB_STAFF_ROLES))],
)


def not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def load_test(db: Session, test_id: int) -> Test | None:
    """Fetch one test with its physician and instrument loaded."""
    return (
        db.query(Test)
        .options(selectinload(Test.physician), selectinload(Test.instrument))
        .filter(Test.id == test_id)
        .first()
    )


@router.post("", response_model=TestResponse, status_code=status.HTTP_201_CREATED)
def create_test(
    body: TestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Create a new test order (intake). The logged-in user is recorded as the collector."""
    if db.get(Patient, body.patient_id) is None:
        raise not_found(f"Patient with ID {body.patient_id} not found")
    if db.get(Physician, body.physician_id) is None:
        raise not_found(f"Physician with ID {body.physician_id} not found")
    if body.instrument_id is not None and db.get(Instrument, body.instrument_id) is None:
        raise not_found(f"Instrument with ID {body.instrument_id} not found")

    if db.query(Test).filter(Test.report_id == body.report_id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Report ID {body.report_id} already exists")
    if db.query(Test).filter(Test.sample_id == body.sample_id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Sample ID {body.sample_id} already exists")

    test = Test(
        **body.model_dump(),
        collected_by_id=current_user.id,
        status=ResultStatus.PENDING,
    )
    try:
        db.add(test)
        db.flush()
        deduct_test_supplies(db, test.test_name, test.id, current_user.id)
        # Include the creation audit in the same transaction as stock consumption.
        db.add(ActivityLog(
            action="test_created", user_id=current_user.id,
            resource_type="test", resource_id=str(test.id),
            details=json.dumps(specimen_log_fields(test)),
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Test conflicts with existing data")
    except Exception:
        db.rollback()
        raise
    db.refresh(test)

    return test


@router.get("", response_model=list[TestResponse])
def list_tests_for_patient(patient_id: int = Query(...), db: Session = Depends(get_db)):
    """List all tests for one patient, newest collection first."""
    if db.get(Patient, patient_id) is None:
        raise not_found(f"Patient with ID {patient_id} not found")

    return (
        db.query(Test)
        .options(selectinload(Test.physician), selectinload(Test.instrument))
        .filter(Test.patient_id == patient_id)
        .order_by(Test.collection_datetime.desc(), Test.id.desc())
        .all()
    )


@router.get("/physicians", response_model=list[PhysicianResponse])
def list_physicians(db: Session = Depends(get_db)):
    """List all registered physicians for test ordering."""
    return db.query(Physician).order_by(Physician.name).all()


@router.post("/physicians", response_model=PhysicianResponse, status_code=status.HTTP_201_CREATED)
def create_physician(body: PhysicianCreate, db: Session = Depends(get_db)):
    """Quickly register an ordering physician if not yet present."""
    existing = db.query(Physician).filter(Physician.name == body.name).first()
    if existing:
        return existing
    physician = Physician(name=body.name)
    db.add(physician)
    db.commit()
    db.refresh(physician)
    return physician


@router.get("/instruments", response_model=list[InstrumentResponse])
def list_instruments(db: Session = Depends(get_db)):
    """List all registered lab instruments and analyzers."""
    return db.query(Instrument).order_by(Instrument.name).all()


@router.get("/{test_id}", response_model=TestResponse)
def get_test(test_id: int, db: Session = Depends(get_db)):
    """Get one test by ID."""
    test = load_test(db, test_id)
    if test is None:
        raise not_found(f"Test with ID {test_id} not found")
    return test


@router.put("/{test_id}", response_model=TestResponse)
def update_test(
    test_id: int,
    body: TestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Update a test: rename it, change its status, or record results/notes."""
    test = load_test(db, test_id)
    if test is None:
        raise not_found(f"Test with ID {test_id} not found")

    before = snapshot_result(test)
    previous_test_name = test.test_name
    changes = body.model_dump(exclude_unset=True)
    # test_name and status are required columns, so an explicit null means "leave it alone"
    for required in ("test_name", "status"):
        if changes.get(required) is None:
            changes.pop(required, None)

    # Results are approved by a technician, then validated by a pathologist.
    role = (current_user.role or "").lower()
    touches_result = any(field in changes for field in (*RESULT_FIELDS, "status"))
    if touches_result and role not in RESULT_ENTRY_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only laboratory technicians, pathologists and "
                            "lab managers may enter or change test results")
    validating = changes.get("status") == ResultStatus.VALIDATED and test.status != ResultStatus.VALIDATED
    editing_validated = test.status == ResultStatus.VALIDATED and touches_result
    if (validating or editing_validated) and role not in RESULT_VALIDATION_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a pathologist or lab manager may validate "
                            "results or change a validated result")

    for field, value in changes.items():
        setattr(test, field, value)

    # The DB only allows a non-pending status once a result exists; give a clear error instead of a 500.
    if test.status != ResultStatus.PENDING and test.result_numeric is None and test.result_text is None:
        requested_status = test.status.value  # read before rollback resets the object
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail=f"A result (numeric or text) is required to set status to '{requested_status}'",
        )

    if ("result_numeric" in changes or "result_text" in changes) and test.results_received_datetime is None:
        test.results_received_datetime = datetime.now(timezone.utc)
        test.performed_by_id = current_user.id

    # A released result must be explicitly delivered again after a correction.
    after = snapshot_result(test)
    release_changed = any(
        before.get(field) != after.get(field)
        for field in (*RESULT_FIELDS, "status")
    )
    if test.portal_available and (release_changed or previous_test_name != test.test_name):
        test.portal_available = False
        test.delivered_at = None
        test.delivered_by_id = None
        test.delivery_email_status = None
        log_activity(db, "result_delivery_revoked", current_user.id, "test", str(test.id), commit=False)

    # Recalculate on every update so a corrected result clears the flag.
    critical = evaluate_critical(test)
    test.is_critical = critical.is_critical

    # Result and status changes get their own entries (result_entered, result_updated,
    # result_status_changed); other edits such as notes are logged as test_updated.
    # Everything is logged in the same transaction as the change.
    log_result_changes(db, current_user.id, test, before)
    log_critical_change(db, current_user.id, test, before, critical.reason)
    # Technicians are notified when a result becomes critical; a cleared flag closes those notifications.
    if test.is_critical and not before.get("is_critical"):
        notify_critical_result(db, test, critical.reason)
    elif not test.is_critical and before.get("is_critical"):
        resolve_critical_result(db, test)
    other_fields = [field for field in changes if field not in (*RESULT_FIELDS, "status")]
    if other_fields:
        log_activity(
            db=db,
            action="test_updated",
            user_id=current_user.id,
            resource_type="test",
            resource_id=str(test.id),
            details={"updated_fields": other_fields},
            commit=False,
        )

    db.commit()
    db.refresh(test)
    return test


@router.post(
    "/{test_id}/generate-barcode",
    response_model=BarcodeResponse,
    status_code=status.HTTP_200_OK,
)
def generate_barcode(
    test_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(SPECIMEN_COLLECTOR)),
):
    """Generate and print unique barcode for specimen tube (SXFT5-162, SXFT5-172).

    Only specimen collectors may generate/print sample barcodes.
    Enforces one-time print policy: subsequent requests for the same test return 409 Conflict.
    """
    test = db.get(Test, test_id)
    if test is None:
        raise not_found(f"Test with ID {test_id} not found")

    if test.barcode_printed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Barcode has already been generated and printed for test {test_id} (one-time print only)",
        )

    # Generate unique barcode if not yet assigned
    if not test.barcode:
        st_val = (
            test.sample_type.value
            if hasattr(test.sample_type, "value")
            else str(test.sample_type)
        )
        test.barcode = generate_sample_barcode(
            sample_id=test.sample_id,
            sample_type=st_val,
            test_id=test.id,
        )

    test.barcode_printed = True
    test.barcode_printed_at = datetime.now(timezone.utc)
    test.barcode_printed_by_id = current_user.id

    db.add(test)
    log_activity(
        db=db,
        action="barcode_printed",
        user_id=current_user.id,
        resource_type="test",
        resource_id=str(test.id),
        details={
            "barcode": test.barcode,
            "sample_id": test.sample_id,
            "test_name": test.test_name,
            "patient_id": test.patient_id,
        },
        commit=False,
    )
    db.commit()
    db.refresh(test)

    payload = format_barcode_payload(test)
    payload["message"] = "Barcode generated and printed successfully (one-time print recorded)."
    return payload


@router.get(
    "/{test_id}/barcode",
    response_model=BarcodeResponse,
    status_code=status.HTTP_200_OK,
)
def get_barcode(
    test_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """View generated barcode label for specimen tube (safe to call repeatedly).

    Enables specimen collectors and laboratory personnel to re-inspect or reprint
    the specimen tube barcode label if it was not printed initially.
    """
    test = db.get(Test, test_id)
    if test is None:
        raise not_found(f"Test with ID {test_id} not found")

    if not test.barcode and not test.barcode_printed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Barcode has not been generated for test {test_id} yet.",
        )

    payload = format_barcode_payload(test)
    payload["message"] = "Barcode label retrieved successfully."
    return payload


@router.delete("/{test_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test(
    test_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Delete a test."""
    test = db.get(Test, test_id)
    if test is None:
        raise not_found(f"Test with ID {test_id} not found")

    test_name, patient_id = test.test_name, test.patient_id
    db.query(Notification).filter(Notification.test_id == test_id).delete(synchronize_session=False)
    db.delete(test)
    db.commit()

    log_activity(
        db=db,
        action="test_deleted",
        user_id=current_user.id,
        resource_type="test",
        resource_id=str(test_id),
        details={"test_name": test_name, "patient_id": patient_id},
    )
    return None


@router.post("/hl7/parse")
def parse_hl7_text(
    payload: HL7ImportRequest,
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Parse HL7-lite .txt format content into structured records without database changes (SXFT5-184)."""
    records = parse_hl7_lite(payload.raw_content)
    return {
        "record_count": len(records),
        "records": [r.to_dict() for r in records],
    }


@router.post("/hl7/import")
def import_hl7_results(
    payload: HL7ImportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*RESULT_ENTRY_ROLES)),
):
    """Parse and merge HL7-lite analyzer results into Test records (SXFT5-184, SXFT5-189).

    Matches by barcode/sample_id, updates test status to completed, handles duplicates,
    and logs every modification.
    """
    records = parse_hl7_lite(payload.raw_content)
    if not records:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No valid HL7-lite result records found in the provided text.",
        )

    summary = merge_hl7_results(db, records, current_user.id)

    # Keep unmatched and duplicate records for the Unmatched Machine Results page.
    failures = record_import_failures(db, summary["results"], records, current_user.id)
    db.commit()
    summary["import_batch_id"] = failures[0].import_batch_id if failures else None
    return summary
