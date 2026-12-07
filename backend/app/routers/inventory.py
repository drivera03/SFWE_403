from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session, selectinload

from app.activity_hooks import INVENTORY_ORDERED, INVENTORY_REMOVED, INVENTORY_USED, log_inventory_change
from app.activity_logger import log_activity
from app.database import get_db
from app.inventory import TEST_SUPPLIES, get_test_supplies
from app.dependencies import LAB_MANAGER, LAB_STAFF_ROLES, SPECIMEN_COLLECTOR, require_role
from app.models.inventory import InventoryItem
from app.models.supply_order import ORDERED, RECEIVED, CANCELLED, SupplyOrder
from app.models.tests import Test
from app.models.user import User
from app.notifications import emit_expiring_soon_notification, emit_low_stock_notification
from app.schemas.inventory import (
    AvailabilityResponse,
    InventoryItemResponse,
    InventoryReceiveRequest,
    InventoryUseRequest,
    LotLookupResponse,
    SupplyCheck,
    SupplyOrderCreate,
    SupplyOrderReceive,
    SupplyOrderResponse,
)


router = APIRouter(
    prefix="/inventory",
    tags=["inventory"],
    dependencies=[Depends(require_role(*LAB_STAFF_ROLES))],
)

LOW_STOCK_RATIO = 0.2


@router.get("", response_model=list[InventoryItemResponse])
def list_inventory(
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """List inventory items, optionally filtered by name or lot/batch number."""
    query = db.query(InventoryItem)
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                InventoryItem.item_name.ilike(term),
                InventoryItem.lot_number.ilike(term),
                InventoryItem.batch_number.ilike(term),
            )
        )
    return query.order_by(InventoryItem.item_name, InventoryItem.id).all()


@router.get("/low-stock", response_model=list[InventoryItemResponse])
def low_stock(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Items whose quantity is below 20% of their reorder threshold.

    ConOps 6.4.2: low-stock notifications go to the lab manager.
    """
    items = (
        db.query(InventoryItem)
        .filter(InventoryItem.quantity < InventoryItem.reorder_threshold * LOW_STOCK_RATIO)
        .order_by(InventoryItem.quantity)
        .all()
    )
    for item in items:
        emit_low_stock_notification(
            item_id=item.id,
            item_name=item.item_name,
            quantity=item.quantity,
            reorder_threshold=item.reorder_threshold,
        )
    return items


@router.get("/expiring", response_model=list[InventoryItemResponse])
def expiring(
    days: int = Query(30, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Items already expired or expiring within `days` from now (default 30).

    ConOps 6.4.6: expiration notifications go to the lab manager.
    """
    cutoff = date.today() + timedelta(days=days)
    items = (
        db.query(InventoryItem)
        .filter(InventoryItem.expiration_date <= cutoff)
        .order_by(InventoryItem.expiration_date)
        .all()
    )
    today = date.today()
    for item in items:
        days_left = (item.expiration_date - today).days if item.expiration_date else None
        emit_expiring_soon_notification(
            item_id=item.id,
            item_name=item.item_name,
            lot_number=item.lot_number,
            expiration_date=item.expiration_date,
            days_until_expiration=days_left,
        )
    return items


@router.post("/receive", response_model=InventoryItemResponse, status_code=status.HTTP_200_OK)
def receive_supplies(
    payload: InventoryReceiveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Update stock when new supplies arrive (or create a new inventory batch/lot)."""
    item: InventoryItem | None = None
    if payload.item_id is not None:
        item = db.get(InventoryItem, payload.item_id)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Inventory item with ID {payload.item_id} not found")
        item.quantity += payload.quantity
        if payload.reorder_threshold is not None:
            item.reorder_threshold = payload.reorder_threshold
        if payload.expiration_date is not None:
            item.expiration_date = payload.expiration_date
        if payload.batch_number is not None:
            item.batch_number = payload.batch_number
        if payload.lot_number is not None:
            item.lot_number = payload.lot_number
        if payload.machine_id is not None:
            item.machine_id = payload.machine_id
    elif payload.lot_number:
        item = (
            db.query(InventoryItem)
            .filter(
                InventoryItem.item_name == payload.item_name,
                InventoryItem.lot_number == payload.lot_number,
            )
            .first()
        )
        if item is not None:
            item.quantity += payload.quantity
            if payload.expiration_date is not None:
                item.expiration_date = payload.expiration_date
            if payload.reorder_threshold is not None:
                item.reorder_threshold = payload.reorder_threshold
            if payload.machine_id is not None:
                item.machine_id = payload.machine_id
            if payload.batch_number is not None:
                item.batch_number = payload.batch_number

    if item is None:
        item = InventoryItem(
            item_name=payload.item_name,
            batch_number=payload.batch_number,
            lot_number=payload.lot_number,
            quantity=payload.quantity,
            expiration_date=payload.expiration_date,
            reorder_threshold=payload.reorder_threshold if payload.reorder_threshold is not None else 0,
            machine_id=payload.machine_id,
        )
        db.add(item)

    db.commit()
    db.refresh(item)

    log_activity(
        db=db,
        action="inventory_received",
        user_id=current_user.id,
        resource_type="inventory",
        resource_id=str(item.id),
        details={
            "item_name": item.item_name,
            "quantity_received": payload.quantity,
            "new_total_quantity": item.quantity,
            "batch_number": item.batch_number,
            "lot_number": item.lot_number,
            "expiration_date": str(item.expiration_date) if item.expiration_date else None,
        },
    )

    return item



@router.get("/check-availability", response_model=AvailabilityResponse)
def check_availability(
    test_name: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(SPECIMEN_COLLECTOR)),
):
    """Check whether the supplies a test type needs are in stock and not expired.

    ConOps 6.3.3: only specimen collectors may check reagent availability.
    """
    needed_items = get_test_supplies(test_name)
    if needed_items is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No supply list for test '{test_name}'")

    today = date.today()
    supplies = []
    for item_name, needed in needed_items.items():
        # Add up every unexpired lot of this item
        available = (
            db.query(func.coalesce(func.sum(InventoryItem.quantity), 0))
            .filter(
                InventoryItem.item_name == item_name,
                or_(InventoryItem.expiration_date.is_(None), InventoryItem.expiration_date >= today),
            )
            .scalar()
        )
        supplies.append(
            SupplyCheck(item_name=item_name, needed=needed, available=available, ok=available >= needed)
        )

    return AvailabilityResponse(
        test_name=test_name,
        available=all(s.ok for s in supplies),
        supplies=supplies,
    )


@router.get("/lookup", response_model=LotLookupResponse)
def lot_lookup(number: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    """Find every inventory item with this batch or lot number, plus tests run on the same machines."""
    items = (
        db.query(InventoryItem)
        .filter(or_(InventoryItem.batch_number == number, InventoryItem.lot_number == number))
        .all()
    )

    machine_ids = {item.machine_id for item in items if item.machine_id is not None}
    tests = []
    if machine_ids:
        tests = (
            db.query(Test)
            .options(selectinload(Test.physician), selectinload(Test.instrument))
            .filter(Test.instrument_id.in_(machine_ids))
            .order_by(Test.collection_datetime.desc())
            .all()
        )

    return LotLookupResponse(items=items, tests=tests)


@router.post("/{item_id}/use", response_model=InventoryItemResponse)
def record_usage(
    item_id: int,
    body: InventoryUseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Record supplies used outside test intake, e.g. calibration or QC runs (ConOps 6.4.5).

    Lab manager only. Stock can't go below zero; the use is logged with its reason.
    """
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Inventory item with ID {item_id} not found")
    previous = item.quantity
    if body.quantity > previous:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Only {previous} of '{item.item_name}' in stock; cannot use {body.quantity}")
    # Guarded update, as in test intake, so concurrent use can never go negative.
    result = db.execute(
        update(InventoryItem)
        .where(InventoryItem.id == item_id, InventoryItem.quantity >= body.quantity)
        .values(quantity=InventoryItem.quantity - body.quantity)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Inventory changed; refresh and try again")
    db.refresh(item)
    log_inventory_change(db, current_user.id, INVENTORY_USED, item, previous_quantity=previous,
                         reason=body.reason, extra={"source": "manual"})
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: int,
    reason: str = Query(..., min_length=1, max_length=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Remove an inventory item and log who removed it, when, and why (ConOps 6.4.7)."""
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Inventory item with ID {item_id} not found")

    # Log before deleting so the item's details are still readable; the removal
    # and its log entry are committed together.
    log_inventory_change(db, current_user.id, INVENTORY_REMOVED, item, reason=reason)
    db.delete(item)
    db.commit()
    return None

# ---------------------------------------------------------------------------
# Supply orders (ConOps 6.4.3): only the lab manager orders new reagents, test
# kits or consumables; any lab staff member may book a delivery in (6.4.4).
# ---------------------------------------------------------------------------

def get_order_or_404(db: Session, order_id: int) -> SupplyOrder:
    order = db.get(SupplyOrder, order_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Supply order {order_id} not found")
    return order


def log_order(db: Session, user_id: int, action: str, order: SupplyOrder, **extra):
    log_activity(
        db=db, action=action, user_id=user_id, resource_type="supply_order", resource_id=str(order.id),
        details={"item_name": order.item_name, "quantity": order.quantity, "supplier": order.supplier,
                 "status": order.status, **extra},
        commit=False,
    )


@router.post("/orders", response_model=SupplyOrderResponse, status_code=status.HTTP_201_CREATED)
def create_supply_order(
    body: SupplyOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Order more of a supply. Lab manager only (ConOps 6.4.3)."""
    order = SupplyOrder(**body.model_dump(), ordered_by_id=current_user.id, status=ORDERED)
    db.add(order)
    db.flush()
    log_order(db, current_user.id, INVENTORY_ORDERED, order)
    db.commit()
    db.refresh(order)
    return order


@router.get("/orders", response_model=list[SupplyOrderResponse])
def list_supply_orders(
    order_status: str | None = Query(None, alias="status", pattern="^(ordered|received|cancelled)$"),
    db: Session = Depends(get_db),
):
    """Supply orders, open ones first, newest first."""
    query = db.query(SupplyOrder)
    if order_status:
        query = query.filter(SupplyOrder.status == order_status)
    orders = query.order_by(SupplyOrder.ordered_at.desc(), SupplyOrder.id.desc()).all()
    return sorted(orders, key=lambda o: o.status != ORDERED)


@router.post("/orders/{order_id}/receive", response_model=SupplyOrderResponse)
def receive_supply_order(
    order_id: int,
    body: SupplyOrderReceive,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*LAB_STAFF_ROLES)),
):
    """Book an ordered delivery into inventory (ConOps 6.4.4) and close the order."""
    order = get_order_or_404(db, order_id)
    if order.status != ORDERED:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order {order_id} is already {order.status}")
    quantity = body.quantity or order.quantity
    order.status = RECEIVED
    order.received_by_id = current_user.id
    order.received_at = datetime.now(timezone.utc)
    order.received_quantity = quantity
    log_order(db, current_user.id, "inventory_order_received", order, received_quantity=quantity)
    # receive_supplies adds the stock, commits (this order's changes with it) and
    # logs the stock change, exactly as a delivery received without an order.
    item = receive_supplies(
        InventoryReceiveRequest(item_name=order.item_name, quantity=quantity, **body.model_dump(exclude={"quantity"})),
        db=db, current_user=current_user,
    )
    order.inventory_item_id = item.id
    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/cancel", response_model=SupplyOrderResponse)
def cancel_supply_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Cancel an open order. Lab manager only."""
    order = get_order_or_404(db, order_id)
    if order.status != ORDERED:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order {order_id} is already {order.status}")
    order.status = CANCELLED
    order.cancelled_at = datetime.now(timezone.utc)
    log_order(db, current_user.id, "inventory_order_cancelled", order)
    db.commit()
    db.refresh(order)
    return order
