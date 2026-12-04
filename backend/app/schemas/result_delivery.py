from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, field_validator


class ResultDeliveryResponse(BaseModel):
    result_id: int
    portal_available: bool
    delivered_at: datetime
    delivered_by_id: int
    email_status: Literal["stubbed", "skipped_no_email"]
    already_delivered: bool

    @field_validator("delivered_at")
    @classmethod
    def assume_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
