"""Orders for new reagents, test kits and consumables (ConOps 6.4.3)."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

ORDERED = "ordered"
RECEIVED = "received"
CANCELLED = "cancelled"


class SupplyOrder(Base):
    __tablename__ = "supply_orders"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_supply_orders_quantity_positive"),
        CheckConstraint("status IN ('ordered', 'received', 'cancelled')", name="ck_supply_orders_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    item_name: Mapped[str] = mapped_column(String(200), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    supplier: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=ORDERED, index=True)

    ordered_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    received_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The inventory lot the delivery was booked into.
    inventory_item_id: Mapped[int | None] = mapped_column(ForeignKey("inventory.id", ondelete="SET NULL"),
                                                          nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
