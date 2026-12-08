from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LabInfoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    website: str | None = None
    address: str | None = None
    owner: str | None = None
    phone: str | None = None
    working_hours: str | None = None
    updated_at: datetime | None = None


class LabInfoUpdate(BaseModel):
    """Body for PUT /lab-info. Every field is replaced; send null to clear an optional one."""

    name: str = Field(min_length=1, max_length=200)
    website: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=255)
    owner: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    working_hours: str | None = Field(default=None, max_length=1000)

    @field_validator("name", "website", "address", "owner", "phone", "working_hours", mode="before")
    @classmethod
    def strip_blank(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("website")
    @classmethod
    def website_is_http(cls, value: str | None) -> str | None:
        if value and not value.lower().startswith(("http://", "https://")):
            value = f"https://{value}"
        return value
