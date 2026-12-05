"""Request bodies for the future EHR / accounting integration (SXFT5-228, SXFT5-229)."""
from datetime import date

from pydantic import BaseModel, Field


class EhrOrderIn(BaseModel):
    """A lab order sent to us by an outside EHR."""
    external_order_id: str = Field(..., min_length=1, max_length=100, description="Order ID in the EHR")
    patient_id: int = Field(..., description="CLMS patient ID")
    test_name: str = Field(..., min_length=1, max_length=200)
    physician_name: str = Field(..., min_length=1, max_length=200)
    notes: str | None = None


class EhrResultExport(BaseModel):
    """Ask CLMS to send one finished test result to the EHR."""
    test_id: int = Field(..., description="CLMS test ID; the test must be validated")


class AccountingExport(BaseModel):
    """Ask CLMS to send purchases in a date range to the accounting system."""
    start: date
    end: date
