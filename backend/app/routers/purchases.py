"""Point-of-sale purchases and receipts (ConOps 6.5.1, 6.6).

SXFT5-206 POST /purchases, SXFT5-207 payment types, SXFT5-208 signature,
SXFT5-209 GET /purchases/{id}/receipt.
"""
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, object_session, selectinload

from app.activity_hooks import log_purchase
from app.database import get_db
from app.dependencies import BILLING_ROLES, require_role
from app.models.lab_info import LabInfo
from app.models.patient import Patient
from app.routers.lab_info import get_lab_info
from app.models.purchase import Purchase
from app.models.user import User
from app.schemas.purchase import PurchaseCreate, ReceiptResponse


router = APIRouter(
    prefix="/purchases",
    tags=["purchases"],
    dependencies=[Depends(require_role(*BILLING_ROLES))],
)


def lab_header_lines(lab: LabInfo | None) -> list[str]:
    """The laboratory's name and contact details for the receipt header (ConOps 6.1.1)."""
    if lab is None:
        return []
    lines = [lab.name.upper().center(50).rstrip()]
    lines += [value.center(50).rstrip() for value in (lab.address, lab.phone, lab.website) if value]
    return lines


def format_receipt_text(
    purchase: Purchase, patient: Patient | None, cashier: User | None, lab: LabInfo | None = None
) -> str:
    """Format an itemized, human-readable receipt for thermal or letterhead printing."""
    date_str = purchase.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    patient_display = (
        f"{patient.first_name} {patient.last_name} (ID: #{patient.id})"
        if patient
        else "Walk-In / Self-Pay"
    )
    if cashier:
        cashier_display = cashier.email or cashier.username or f"User #{cashier.id}"
    else:
        cashier_display = f"Cashier #{purchase.cashier_id}"

    lines = [
        "==================================================",
        "          CLMS CLINICAL LABORATORY RECEIPT        ",
        *lab_header_lines(lab),
        "==================================================",
        f"Receipt #:      {purchase.receipt_number}",
        f"Date:           {date_str}",
        f"Cashier:        {cashier_display}",
        f"Patient:        {patient_display}",
        f"Payment Method: {purchase.payment_method.upper()}",
        f"Status:         {purchase.status.upper()}",
        f"Signed By:      {purchase.signature_name or 'NOT SIGNED'}"
        + (" (signature on file)" if purchase.signature_image else ""),
        "--------------------------------------------------",
        f"{'Item Description':<36} {'Amount':>11}",
        "--------------------------------------------------",
    ]

    for item in purchase.items:
        desc = item.get("description", "Lab Service")[:35]
        amt = float(item.get("amount", 0.0))
        lines.append(f"{desc:<36} ${amt:>10.2f}")

    lines.extend([
        "--------------------------------------------------",
        f"{'TOTAL PAID:':<36} ${float(purchase.total):>10.2f}",
        "==================================================",
        "        Thank you for your visit to CLMS!         ",
        "==================================================",
    ])
    return "\n".join(lines)


def build_receipt_response(
    purchase: Purchase, patient: Patient | None, cashier: User | None, lab: LabInfo | None = None
) -> ReceiptResponse:
    """Turn a saved purchase into the receipt the API returns."""
    if lab is None and object_session(purchase) is not None:
        lab = get_lab_info(object_session(purchase))
    patient_name = f"{patient.first_name} {patient.last_name}" if patient else None
    cashier_name = (cashier.email or cashier.username) if cashier else None
    return ReceiptResponse(
        id=purchase.id,
        receipt_number=purchase.receipt_number,
        patient_id=purchase.patient_id,
        patient_name=patient_name,
        cashier_id=purchase.cashier_id,
        cashier_name=cashier_name,
        total=float(purchase.total),
        payment_method=purchase.payment_method,
        status=purchase.status,
        items=purchase.items,
        notes=purchase.notes,
        signature_confirmed=purchase.signature_confirmed,
        signature_name=purchase.signature_name,
        signature_image=purchase.signature_image,
        signed_at=purchase.signed_at,
        created_at=purchase.created_at,
        formatted_receipt=format_receipt_text(purchase, patient, cashier, lab),
    )


def get_purchase_or_404(db: Session, purchase_id: int) -> Purchase:
    purchase = (
        db.query(Purchase)
        .options(selectinload(Purchase.patient), selectinload(Purchase.cashier))
        .filter(Purchase.id == purchase_id)
        .first()
    )
    if purchase is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Purchase with ID {purchase_id} not found",
        )
    return purchase


@router.post("", response_model=ReceiptResponse, status_code=status.HTTP_201_CREATED)
def create_purchase(
    body: PurchaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*BILLING_ROLES)),
):
    """Complete a point-of-sale purchase and return its receipt (SXFT5-206).

    Needs a cashier, billing or manager role, a cash/debit/credit payment
    type (SXFT5-207) and the customer's signature (SXFT5-208).
    Logs a purchase_completed activity event.
    """
    if not body.signature_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Customer must confirm and sign before the purchase is completed",
        )

    patient = None
    if body.patient_id is not None:
        patient = db.get(Patient, body.patient_id)
        if patient is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient with ID {body.patient_id} not found",
            )

    items_data = [item.model_dump() for item in body.items]
    computed_total = sum(Decimal(str(item["amount"])) for item in items_data)
    # The total always comes from the line items so a client can't change the price.
    cents = Decimal("0.01")
    if body.total is not None and Decimal(str(body.total)).quantize(cents) != computed_total.quantize(cents):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Total does not match the sum of the line items",
        )
    total_val = computed_total

    # Generate unique receipt number: RCP-YYYYMMDD-XXXX
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    unique_suffix = uuid.uuid4().hex[:6].upper()
    receipt_num = f"RCP-{date_part}-{unique_suffix}"

    purchase = Purchase(
        receipt_number=receipt_num,
        patient_id=body.patient_id,
        cashier_id=current_user.id,
        total=total_val,
        payment_method=body.payment_method,
        status="completed",
        items_json=json.dumps(items_data),
        notes=body.notes,
        signature_confirmed=True,
        signature_name=body.signature_name,
        signature_image=body.signature_image,
        signed_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    db.add(purchase)
    db.flush()

    # Collect test IDs for audit log hook
    test_ids = [item["test_id"] for item in items_data if item.get("test_id") is not None]

    # Transactional activity hook
    log_purchase(
        db=db,
        user_id=current_user.id,
        purchase_id=purchase.id,
        total=total_val,
        payment_method=purchase.payment_method,
        patient_id=purchase.patient_id,
        test_ids=test_ids,
        extra={"receipt_number": purchase.receipt_number},
    )

    db.commit()
    db.refresh(purchase)

    return build_receipt_response(purchase, patient, current_user)


@router.get("/{purchase_id}/receipt", response_model=ReceiptResponse)
def get_purchase_receipt(
    purchase_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*BILLING_ROLES)),
):
    """Get the receipt for a purchase (SXFT5-209)."""
    purchase = get_purchase_or_404(db, purchase_id)
    return build_receipt_response(purchase, purchase.patient, purchase.cashier)


@router.get("/{purchase_id}", response_model=ReceiptResponse)
def get_purchase(
    purchase_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*BILLING_ROLES)),
):
    """Get a purchase by ID. Returns the same data as /receipt."""
    purchase = get_purchase_or_404(db, purchase_id)
    return build_receipt_response(purchase, purchase.patient, purchase.cashier)


@router.get("", response_model=list[ReceiptResponse])
def list_purchases(
    patient_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(*BILLING_ROLES)),
):
    """List recent purchases/receipts, optionally filtered by patient."""
    query = (
        db.query(Purchase)
        .options(selectinload(Purchase.patient), selectinload(Purchase.cashier))
        .order_by(Purchase.created_at.desc(), Purchase.id.desc())
    )
    if patient_id is not None:
        query = query.filter(Purchase.patient_id == patient_id)

    lab = get_lab_info(db)
    return [build_receipt_response(p, p.patient, p.cashier, lab) for p in query.all()]