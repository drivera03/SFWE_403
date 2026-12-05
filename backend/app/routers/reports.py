"""Report endpoints (ConOps 6.6).

SXFT5-216 GET /reports/financial?start=&end=
SXFT5-217 GET /reports/inventory?start=&end=
SXFT5-218 GET /reports/operational (turnaround time, machine performance)

Dates are inclusive and read as UTC days: start=2026-12-01&end=2026-12-01
covers all of December 1.
"""
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from statistics import median

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.activity_hooks import INVENTORY_REMOVED
from app.database import get_db
from app.dependencies import LAB_MANAGER, require_role
from app.models.activity_log import ActivityLog
from app.models.inventory import InventoryItem
from app.models.maintenance import MaintenanceLog
from app.models.purchase import Purchase
from app.models.tests import Instrument, Test
from app.routers.inventory import LOW_STOCK_RATIO

router = APIRouter(prefix="/reports", tags=["reports"])

FINANCIAL_ROLES = (LAB_MANAGER, "billing")
EXPIRING_SOON_DAYS = 30
INVENTORY_RECEIVED = "inventory_received"
INVENTORY_DEDUCTED = "inventory_deducted"
DONE_STATUSES = {"completed", "validated"}


def to_utc_range(start: date, end: date) -> tuple[datetime, datetime]:
    """Turn inclusive start/end dates into [start 00:00 UTC, day after end 00:00 UTC)."""
    if start > end:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "start must be on or before end")
    low = datetime.combine(start, time.min, tzinfo=timezone.utc)
    high = datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return low, high


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite gives back naive datetimes and Postgres gives aware ones; treat both as UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def money(value: Decimal) -> float:
    return float(Decimal(value).quantize(Decimal("0.01")))


def status_text(value) -> str:
    return getattr(value, "value", value) or ""


def turnaround_summary(hours: list[float]) -> dict:
    """Count, average, median, min and max turnaround in hours (None when there is no data)."""
    if not hours:
        return {"count": 0, "average_hours": None, "median_hours": None, "min_hours": None, "max_hours": None}
    return {
        "count": len(hours),
        "average_hours": round(sum(hours) / len(hours), 2),
        "median_hours": round(median(hours), 2),
        "min_hours": round(min(hours), 2),
        "max_hours": round(max(hours), 2),
    }


def turnaround_hours(test: Test) -> float | None:
    """Hours from specimen collection to results received, or None if results aren't in."""
    collected = as_utc(test.collection_datetime)
    received = as_utc(test.results_received_datetime)
    if collected is None or received is None or received < collected:
        return None
    return (received - collected).total_seconds() / 3600


@router.get("/financial")
def financial_report(
    start: date = Query(..., description="First day to include (YYYY-MM-DD)"),
    end: date = Query(..., description="Last day to include (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    _user=Depends(require_role(*FINANCIAL_ROLES)),
):
    """Sales, refunds and net revenue for a date range (SXFT5-216)."""
    low, high = to_utc_range(start, end)
    purchases = (
        db.query(Purchase)
        .filter(Purchase.created_at >= low, Purchase.created_at < high)
        .order_by(Purchase.created_at, Purchase.id)
        .all()
    )

    gross = Decimal("0")
    refunds = Decimal("0")
    completed_count = 0
    refunded_count = 0
    by_method: dict[str, dict] = defaultdict(lambda: {"count": 0, "total": Decimal("0")})
    by_day: dict[str, dict] = defaultdict(lambda: {"count": 0, "total": Decimal("0")})

    for purchase in purchases:
        amount = Decimal(purchase.total or 0)
        gross += amount
        if purchase.status == "refunded":
            refunds += amount
            refunded_count += 1
            continue
        completed_count += 1
        by_method[purchase.payment_method]["count"] += 1
        by_method[purchase.payment_method]["total"] += amount
        day = as_utc(purchase.created_at).date().isoformat()
        by_day[day]["count"] += 1
        by_day[day]["total"] += amount

    net = gross - refunds
    return {
        "report": "financial",
        "start": start,
        "end": end,
        "transaction_count": len(purchases),
        "completed_count": completed_count,
        "refunded_count": refunded_count,
        "gross_sales": money(gross),
        "refunds": money(refunds),
        "net_revenue": money(net),
        "average_sale": money(net / completed_count) if completed_count else 0.0,
        "by_payment_method": [
            {"payment_method": method, "count": row["count"], "total": money(row["total"])}
            for method, row in sorted(by_method.items())
        ],
        "daily": [
            {"date": day, "count": row["count"], "total": money(row["total"])}
            for day, row in sorted(by_day.items())
        ],
    }


@router.get("/inventory")
def inventory_report(
    start: date = Query(..., description="First day to include (YYYY-MM-DD)"),
    end: date = Query(..., description="Last day to include (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    _user=Depends(require_role(LAB_MANAGER)),
):
    """Supplies received, used and removed in a date range, plus current stock alerts (SXFT5-217).

    Movement comes from the activity log. low_stock, expiring_soon, expired and
    on_hand describe stock as it is now, not as of `end`.
    """
    low, high = to_utc_range(start, end)
    logs = (
        db.query(ActivityLog)
        .filter(
            ActivityLog.resource_type == "inventory",
            ActivityLog.action.in_([INVENTORY_RECEIVED, INVENTORY_DEDUCTED, INVENTORY_REMOVED]),
            ActivityLog.timestamp >= low,
            ActivityLog.timestamp < high,
        )
        .all()
    )

    movement: dict[str, dict] = defaultdict(lambda: {"received": 0, "used": 0, "removed": 0})
    for log in logs:
        try:
            details = json.loads(log.details or "{}")
        except ValueError:
            continue
        name = details.get("item_name") or "Unknown"
        if log.action == INVENTORY_RECEIVED:
            movement[name]["received"] += int(details.get("quantity_received") or 0)
        elif log.action == INVENTORY_DEDUCTED:
            movement[name]["used"] += int(details.get("quantity_deducted") or 0)
        elif log.action == INVENTORY_REMOVED:
            movement[name]["removed"] += int(details.get("quantity") or 0)

    items = db.query(InventoryItem).order_by(InventoryItem.item_name, InventoryItem.id).all()
    on_hand: dict[str, int] = defaultdict(int)
    for item in items:
        on_hand[item.item_name] += item.quantity

    today = date.today()
    soon = today + timedelta(days=EXPIRING_SOON_DAYS)

    def lot(item: InventoryItem) -> dict:
        return {
            "id": item.id,
            "item_name": item.item_name,
            "lot_number": item.lot_number,
            "quantity": item.quantity,
            "reorder_threshold": item.reorder_threshold,
            "expiration_date": item.expiration_date,
        }

    names = sorted(set(movement) | set(on_hand))
    return {
        "report": "inventory",
        "start": start,
        "end": end,
        "totals": {
            "received": sum(row["received"] for row in movement.values()),
            "used": sum(row["used"] for row in movement.values()),
            "removed": sum(row["removed"] for row in movement.values()),
        },
        "items": [
            {"item_name": name, **movement[name], "on_hand": on_hand.get(name, 0)}
            for name in names
        ],
        # Same rule as GET /inventory/low-stock
        "low_stock": [lot(i) for i in items if i.quantity < i.reorder_threshold * LOW_STOCK_RATIO],
        "expiring_soon": [
            lot(i) for i in items
            if i.quantity > 0 and i.expiration_date and today <= i.expiration_date <= soon
        ],
        "expired": [
            lot(i) for i in items
            if i.quantity > 0 and i.expiration_date and i.expiration_date < today
        ],
    }


@router.get("/operational")
def operational_report(
    start: date | None = Query(None, description="Optional first collection day (YYYY-MM-DD)"),
    end: date | None = Query(None, description="Optional last collection day (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    _user=Depends(require_role(LAB_MANAGER)),
):
    """Test turnaround time and machine performance (SXFT5-218).

    Turnaround = collection_datetime to results_received_datetime, in hours.
    With no start/end the report covers every test.
    """
    if (start is None) != (end is None):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Give both start and end, or neither")

    query = db.query(Test)
    maintenance_query = db.query(MaintenanceLog)
    if start is not None:
        low, high = to_utc_range(start, end)
        query = query.filter(Test.collection_datetime >= low, Test.collection_datetime < high)
        maintenance_query = maintenance_query.filter(
            MaintenanceLog.maintenance_date >= low, MaintenanceLog.maintenance_date < high
        )
    tests = query.all()
    maintenance_in_range = maintenance_query.all()

    status_counts: dict[str, int] = defaultdict(int)
    all_hours: list[float] = []
    hours_by_test: dict[str, list[float]] = defaultdict(list)
    tests_by_machine: dict[int, list[Test]] = defaultdict(list)

    for test in tests:
        status_counts[status_text(test.status)] += 1
        hours = turnaround_hours(test)
        if hours is not None:
            all_hours.append(hours)
            hours_by_test[test.test_name].append(hours)
        if test.instrument_id is not None:
            tests_by_machine[test.instrument_id].append(test)

    today = date.today()
    machines = []
    for instrument in db.query(Instrument).order_by(Instrument.name).all():
        machine_tests = tests_by_machine.get(instrument.id, [])
        done = [t for t in machine_tests if status_text(t.status) in DONE_STATUSES]
        latest = (
            db.query(MaintenanceLog)
            .filter(MaintenanceLog.instrument_id == instrument.id)
            .order_by(MaintenanceLog.maintenance_date.desc(), MaintenanceLog.id.desc())
            .first()
        )
        next_due = latest.next_due_date if latest else None
        machines.append({
            "instrument_id": instrument.id,
            "name": instrument.name,
            "tests_run": len(machine_tests),
            "tests_completed": len(done),
            "tests_pending": len(machine_tests) - len(done),
            "completion_rate": round(len(done) / len(machine_tests), 2) if machine_tests else None,
            "turnaround": turnaround_summary(
                [h for h in (turnaround_hours(t) for t in machine_tests) if h is not None]
            ),
            "maintenance_count": sum(1 for m in maintenance_in_range if m.instrument_id == instrument.id),
            "last_maintenance": latest.maintenance_date if latest else None,
            "next_maintenance_due": next_due,
            "maintenance_overdue": bool(next_due and next_due < today),
        })

    return {
        "report": "operational",
        "start": start,
        "end": end,
        "test_count": len(tests),
        "status_counts": dict(sorted(status_counts.items())),
        "turnaround": turnaround_summary(all_hours),
        "turnaround_by_test": [
            {"test_name": name, **turnaround_summary(hours)}
            for name, hours in sorted(hours_by_test.items())
        ],
        "machines": machines,
    }
