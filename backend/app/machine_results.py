"""Record analyzer results that an import could not apply to a test.

The HL7 analyzer import (app/hl7_matcher.py on main) returns a summary whose
"results" list holds one entry per record, each with a "status" of "merged",
"duplicate" or "unmatched", plus "barcode", "message" and, for duplicates of an
existing test, "test_id". To keep the failures, call this from the import
endpoint after merging, before returning the summary:

    summary = merge_hl7_results(db, records, current_user.id)
    record_import_failures(db, summary["results"], records, current_user.id)
    db.commit()

Like the activity-log hooks, this only adds rows to the session; the caller commits.
"""

import uuid
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.models.machine_result import FAILURE_REASONS, MachineResultFailure


def _get(record: Any, field: str) -> Any:
    if record is None:
        return None
    if isinstance(record, Mapping):
        return record.get(field)
    return getattr(record, field, None)


def _clip(value: Any, length: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:length] if text else None


def record_import_failures(
    db: Session,
    results: Iterable[Mapping[str, Any]],
    records: Iterable[Any] = (),
    imported_by_id: int | None = None,
    batch_id: str | None = None,
) -> list[MachineResultFailure]:
    """Store every unmatched or duplicate entry from an import summary.

    `records` are the parsed analyzer records (objects or dicts with barcode,
    test_name, result_numeric, result_text, units, raw_line). They supply the
    values the analyzer sent; records sharing a barcode are paired with results
    in order. Returns the rows added.
    """
    batch_id = batch_id or uuid.uuid4().hex
    by_barcode: dict[str, deque] = defaultdict(deque)
    for record in records:
        by_barcode[(_get(record, "barcode") or "").strip()].append(record)

    added: list[MachineResultFailure] = []
    for result in results:
        reason = result.get("status")
        barcode = (result.get("barcode") or "").strip()
        queue = by_barcode.get(barcode)
        # Merged entries consume their record too, keeping later pairings in order.
        record = queue.popleft() if queue else None
        if reason not in FAILURE_REASONS:
            continue

        failure = MachineResultFailure(
            reason=reason,
            message=_clip(result.get("message"), 500) or f"Analyzer result was not applied ({reason}).",
            barcode=_clip(barcode, 100) or "(no barcode)",
            test_name=_clip(_get(record, "test_name") or result.get("test_name"), 200),
            result_numeric=_get(record, "result_numeric"),
            result_text=_clip(_get(record, "result_text"), 200),
            units=_clip(_get(record, "units"), 50),
            raw_line=_get(record, "raw_line") or None,
            matched_test_id=result.get("test_id"),
            import_batch_id=batch_id,
            imported_by_id=imported_by_id,
        )
        db.add(failure)
        added.append(failure)

    db.flush()
    return added
