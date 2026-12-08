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
    password: str = Field(min_length=8)
    # Required: lab managers must choose the role explicitly.
    role: str
    # Required when role is "patient": links the account to its patient record.
    patient_id: int | None = Field(None, gt=0, description="Manager-assigned patient record for a patient account")
    # Required when role is "physician": links the account to its physician record.
    physician_id: int | None = Field(None, gt=0)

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
        # bcrypt only accepts up to 72 bytes; longer passwords would fail on hashing.
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return v

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        cleaned = v.strip().lower().replace(" ", "_")
        if cleaned not in VALID_ROLES:
            raise ValueError(f"Invalid role '{v}'. Allowed roles are: {', '.join(sorted(VALID_ROLES))}")
        return cleaned

    @model_validator(mode="after")
    def patient_requires_record(self):
        if self.role == "patient" and self.patient_id is None:
            raise ValueError("patient_id is required for patient accounts")
        if self.role == "physician" and self.physician_id is None:
            raise ValueError("physician_id is required for physician accounts")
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
    # True until the user replaces the temporary password from the lab manager.
    must_change_password: bool = False


class UserResponse(BaseModel):
    id: int
    username: str | None = None
    email: str | None = None
    role: str
    is_locked: bool = False
    failed_attempts: int = 0
    patient_id: int | None = None
    physician_id: int | None = None

    class Config:
        from_attributes = True


class UnlockResponse(BaseModel):
    message: str
    user_id: int
    is_locked: bool
    failed_attempts: int


class ChangePasswordRequest(BaseModel):
    current_password: str
    # Same rules as account creation: 8 characters to 72 bytes (bcrypt's limit).
    new_password: str = Field(min_length=8)

    @field_validator("new_password")
    @classmethod
    def new_password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value
