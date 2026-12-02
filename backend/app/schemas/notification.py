from datetime import datetime

from pydantic import BaseModel


class NotificationResponse(BaseModel):
    """An open notification, with enough of the test to show it and link to it."""

    id: int
    type: str
    message: str | None = None
    created_at: datetime | None = None
    test_id: int
    patient_id: int
    patient_name: str | None = None
    test_name: str
    result_numeric: float | None = None
    result_text: str | None = None
    units: str | None = None
