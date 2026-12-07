from collections.abc import Iterable
from typing import Any
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.database import get_db
from app.models.user import User
from app.security import decode_access_token

http_bearer = HTTPBearer(auto_error=False)

# Role names (see ConOps 6.1.3 User Types).
LAB_MANAGER = "lab_manager"
SPECIMEN_COLLECTOR = "specimen_collector"
CASHIER = "cashier"
BILLING = "billing"

# "Laboratory personnel" / "laboratory staff" in the ConOps. External users
# (patients and healthcare providers/physicians) are deliberately excluded.
LAB_STAFF_ROLES = (
    LAB_MANAGER,
    "manager",
    SPECIMEN_COLLECTOR,
    "technician",
    "lab_technician",
    "pathologist",
    CASHIER,
    BILLING,
)

# Results (ConOps section 4, Result Validation): results are approved first by a
# technician and then by a pathologist. Entering or changing a result or its
# status is limited to RESULT_ENTRY_ROLES; final validation, and changing a
# result that is already validated, to RESULT_VALIDATION_ROLES (the same roles
# that may release results). Mirrored in frontend/src/utils/results.js.
RESULT_ENTRY_ROLES = (LAB_MANAGER, "manager", "technician", "lab_technician", "pathologist")
RESULT_VALIDATION_ROLES = (LAB_MANAGER, "manager", "pathologist")

# Billing / point-of-sale (purchases, receipts). Mirrored on the frontend by
# CHECKOUT_ROLES in frontend/src/utils/pricing.js.
BILLING_ROLES = (CASHIER, BILLING, LAB_MANAGER, "manager")



# Until a user replaces the temporary password the lab manager gave them
# (ConOps 6.2.3), these are the only endpoints their account may call.
PASSWORD_CHANGE_ALLOWED_PATHS = frozenset({"/auth/me", "/auth/change-password", "/auth/logout"})
PASSWORD_CHANGE_REQUIRED = "Password change required: choose your own password before continuing."


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(http_bearer),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency to extract and verify the JWT from Authorization: Bearer <token>

    and return the matching user from the database.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if credentials.scheme.lower() != "bearer" or not credentials.credentials or not credentials.credentials.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials.strip()

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user: User | None = None
    if isinstance(sub, int) or (isinstance(sub, str) and sub.isdigit()):
        user = db.query(User).filter(User.id == int(sub)).first()

    if not user and isinstance(sub, str):
        user = db.query(User).filter(User.email == sub).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # If the token contains a verified role claim, use it for the active session context
    # The token's role is the active role for this request (a lab manager may be
    # testing as another role). Keep the stored role as account_role, and set the
    # active one without marking the row changed, so a commit later in the request
    # can never write the active role over the account's real role.
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_ALLOWED_PATHS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=PASSWORD_CHANGE_REQUIRED,
            headers={"X-Password-Change-Required": "true"},
        )

    user.account_role = user.role
    token_role = payload.get("role")
    if token_role:
        set_committed_value(user, "role", token_role)

    return user


def require_role(*roles: str | Iterable[str]):
    """Reusable role-gating dependency factory built on get_current_user().

    Endpoints declare which roles may access them, e.g.:
        Depends(require_role("lab_manager"))
        Depends(require_role("lab_manager", "technician"))

    Raises HTTP 403 Forbidden if the authenticated user's role is not authorized.
    """
    allowed_roles: set[str] = set()
    for role in roles:
        if isinstance(role, str):
            allowed_roles.add(role)
        elif hasattr(role, "__iter__"):
            allowed_roles.update(str(r) for r in role)
        else:
            allowed_roles.add(str(role))

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = getattr(current_user, "role", None) or ""
        normalized_allowed = {r.lower() for r in allowed_roles}
        if "lab_manager" in normalized_allowed:
            normalized_allowed.add("manager")

        if user_role not in allowed_roles and user_role.lower() not in normalized_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operation not permitted",
            )
        return current_user

    return role_checker
