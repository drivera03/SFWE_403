"""Responses for staged analyzer uploads."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class MachineResultRawResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    message_id: str | None
    raw_payload: str
    received_at: datetime
    status: Literal["pending"]
    error_message: str | None


class UnmatchedMachineResultsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[MachineResultRawResponse]
