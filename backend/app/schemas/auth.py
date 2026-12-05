from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

VALID_ROLES = {
    "lab_manager",
    "specimen_collector",
    "technician",
    "lab_technician",
    "pathologist",
    "billing",
    "cashier",
    "physician",
    "patient",
}


class LoginRequest(BaseModel):
    email: str
    password: str


class SwitchRoleRequest(BaseModel):
    role: str


class RegisterRequest(BaseModel):
    username: str | None = None
    email: str | None = None
    password: str
    role: str = "technician"
    # Required for patient and physician accounts: the record the account may see.
    patient_id: int | None = None
    physician_id: int | None = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("Username cannot be empty")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not v or len(v) < 1:
            raise ValueError("Password cannot be empty")
        return v

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        cleaned = v.strip().lower().replace(" ", "_")
        if cleaned not in VALID_ROLES:
            raise ValueError(f"Invalid role '{v}'. Allowed roles are: {', '.join(sorted(VALID_ROLES))}")
        return cleaned

    @model_validator(mode="after")
    def check_record_link(self):
        if self.role == "patient":
            if self.patient_id is None:
                raise ValueError("patient_id is required for a patient account")
            if self.physician_id is not None:
                raise ValueError("A patient account cannot be linked to a physician")
        elif self.role == "physician":
            if self.physician_id is None:
                raise ValueError("physician_id is required for a physician account")
            if self.patient_id is not None:
                raise ValueError("A physician account cannot be linked to a patient")
        elif self.patient_id is not None or self.physician_id is not None:
            raise ValueError("Only patient and physician accounts are linked to a record")
        return self


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=8)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        local, separator, domain = cleaned.partition("@")
        if (
            not separator or not local or "." not in domain
            or domain.startswith(".") or domain.endswith(".") or "@" in domain
            or any(c.isspace() for c in cleaned)
        ):
            raise ValueError("Enter a valid email address")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    username: str | None = None
    email: str | None = None
    role: str
    is_locked: bool = False
    failed_attempts: int = 0

    class Config:
        from_attributes = True


class UnlockResponse(BaseModel):
    message: str
    user_id: int
    is_locked: bool
    failed_attempts: int


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
