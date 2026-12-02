from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.tests import Test
from app.models.user import User

# Why an analyzer result could not be applied to a test.
UNMATCHED = "unmatched"   # no test order matched the barcode / sample ID
DUPLICATE = "duplicate"   # the test already had a result, or the barcode repeated in the batch
FAILURE_REASONS = (UNMATCHED, DUPLICATE)


class MachineResultFailure(Base):
    """An analyzer (machine) result that an import could not apply to a test.

    Kept so technicians can see what failed and why, and mark it resolved once handled.
    """

    __tablename__ = "machine_result_failures"

    id: Mapped[int] = mapped_column(primary_key=True)
    reason: Mapped[str] = mapped_column(String(20), index=True)
    message: Mapped[str] = mapped_column(String(500))

    # What the analyzer sent
    barcode: Mapped[str] = mapped_column(String(100), index=True)
    test_name: Mapped[str | None] = mapped_column(String(200))
    result_numeric: Mapped[float | None] = mapped_column(Numeric(12, 4))
    result_text: Mapped[str | None] = mapped_column(String(200))
    units: Mapped[str | None] = mapped_column(String(50))
    raw_line: Mapped[str | None] = mapped_column(Text)

    # For duplicates: the test that already had a result
    matched_test_id: Mapped[int | None] = mapped_column(ForeignKey("tests.id", ondelete="SET NULL"))

    # Which import it came from
    import_batch_id: Mapped[str | None] = mapped_column(String(64), index=True)
    imported_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    # Resolution
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note: Mapped[str | None] = mapped_column(String(500))

    matched_test: Mapped[Test | None] = relationship()
    imported_by: Mapped[User | None] = relationship(foreign_keys=[imported_by_id])
    resolved_by: Mapped[User | None] = relationship(foreign_keys=[resolved_by_id])
