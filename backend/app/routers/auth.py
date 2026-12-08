import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import LAB_MANAGER, get_current_user, require_role
from app.models.patient import Patient
from app.models.tests import Physician
from app.models.user import User
from app.schemas.auth import (
    VALID_ROLES,
    LoginRequest,
    SwitchRoleRequest,
    TokenResponse,
    RegisterRequest,
    UserResponse,
    UnlockResponse,
    ChangePasswordRequest,
)
from app.security import verify_password, create_access_token, password_hash, DUMMY_HASH
from app.mailer import send_email
from app.notifications import emit_lockout_notification
from app.activity_logger import log_activity

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15

# Maintained for backwards compatibility with tests
_FAKE_USERS = {
    "tech@example.com": {
        "id": 1,
        "email": "tech@example.com",
        "role": "technician",
        "password_hash": password_hash.hash("changeme123"),
        "failed_login_attempts": 0,
        "locked_until": None,
    },
    "mason@example.com": {
        "id": 2,
        "email": "mason@example.com",
        "role": "manager",
        "password_hash": password_hash.hash("password456"),
        "failed_login_attempts": 0,
        "locked_until": None,
    },
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes even for timezone-aware columns; treat them as UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def get_user_by_email(db: Session, email: str) -> User | None:
    cleaned = email.strip().lower()
    return db.query(User).filter(
        or_(User.email == cleaned, User.username == email.strip())
    ).first()


def record_failed_login(db: Session, user: User) -> int:
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    user.failed_attempts = user.failed_login_attempts
    db.commit()
    return user.failed_login_attempts


def reset_failed_logins(db: Session, user: User) -> None:
    user.failed_login_attempts = 0
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()


def lock_account(db: Session, user: User, email: str | None = None, failed_attempts: int | None = None) -> None:
    """Lock the account and email every lab manager (ConOps 6.2.6)."""
    locked_until = now_utc() + timedelta(minutes=LOCKOUT_MINUTES)
    user.locked_until = locked_until
    user.is_locked = True
    db.commit()
    who = email or user.email or user.username
    emit_lockout_notification(user_id=user.id, email=who, locked_until=locked_until)

    managers = db.query(User).filter(User.role.in_((LAB_MANAGER, "manager")), User.email.isnot(None)).all()
    recipients = [m.email for m in managers]
    email_status = send_email(
        recipients,
        subject=f"CLMS account locked: {who}",
        body=(
            f"The CLMS account {who} (user ID {user.id}) was locked after "
            f"{failed_attempts or MAX_FAILED_ATTEMPTS} failed sign-in attempts in a row.\n\n"
            f"It unlocks automatically at {locked_until:%Y-%m-%d %H:%M} UTC, or a lab manager can "
            "unlock it now from Unlock Users in CLMS.\n\n"
            "If this was not the account owner, review the activity log for this account."
        ),
    )
    log_activity(db=db, action="account_locked", user_id=user.id, resource_type="user",
                 resource_id=str(user.id),
                 details={"failed_attempts": failed_attempts, "locked_until": locked_until.isoformat(),
                          "notified": recipients, "email_status": email_status})


def is_locked(user: User) -> bool:
    if user.is_locked and user.locked_until is None:
        return True
    locked_until = as_utc(user.locked_until)
    return locked_until is not None and locked_until > now_utc()


def clear_expired_lock(db: Session, user: User) -> None:
    locked_until = as_utc(user.locked_until)
    if locked_until is not None and locked_until <= now_utc():
        user.is_locked = False
        reset_failed_logins(db, user)


def locked_error(user: User) -> HTTPException:
    locked_until = as_utc(user.locked_until)
    if locked_until:
        retry_after = max(1, int((locked_until - now_utc()).total_seconds()))
    else:
        retry_after = LOCKOUT_MINUTES * 60
    return HTTPException(
        status.HTTP_423_LOCKED,
        "Account temporarily locked. Try again later.",
        headers={"Retry-After": str(retry_after)},
    )


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = get_user_by_email(db, body.email)

    if user:
        clear_expired_lock(db, user)
        if is_locked(user):
            logger.warning("Login blocked, account locked user_id=%s", user.id)
            raise locked_error(user)

    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not user or not ok:
        if user:
            count = record_failed_login(db, user)
            logger.warning("Failed login for user_id=%s (attempts=%s)", user.id, count)
            # ConOps 6.5.1: log login transactions, including failed ones.
            log_activity(db=db, action="user_login_failed", user_id=user.id, resource_type="user",
                         resource_id=str(user.id), details={"failed_attempts": count})
            if count >= MAX_FAILED_ATTEMPTS:
                lock_account(db, user, email=body.email, failed_attempts=count)
                logger.warning("Account locked user_id=%s until %s", user.id, user.locked_until)
                raise locked_error(user)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    reset_failed_logins(db, user)
    log_activity(db=db, action="user_login", user_id=user.id, resource_type="user",
                 resource_id=str(user.id), details={"email": user.email, "role": user.role})
    return TokenResponse(access_token=create_access_token(str(user.id), user.role),
                         must_change_password=bool(user.must_change_password))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record a sign-out (ConOps 6.5.1). Tokens are stateless; the client discards its token."""
    log_activity(db=db, action="user_logout", user_id=current_user.id, resource_type="user",
                 resource_id=str(current_user.id), details={"email": current_user.email})


@router.post("/switch-role", response_model=TokenResponse)
def switch_active_role(
    body: SwitchRoleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Testing aid: a lab manager can act as another staff role to check what it sees.

    Only lab manager accounts may switch, so no other account can grant itself
    more access. The account's stored role never changes; the new role lives
    only in the returned token, and switching back to lab_manager is always
    possible.
    """
    new_role = body.role.lower().strip()

    # Patient accounts may never take on a staff role: that would expose every
    # patient's records.
    if getattr(current_user, "patient_id", None) is not None or current_user.role == "patient":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Patient accounts cannot switch roles")
    # Likewise a provider account sees only the tests its physician ordered.
    if getattr(current_user, "physician_id", None) is not None or current_user.role == "physician":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Physician accounts cannot switch roles")
    # Patient and physician accounts must be linked to a record, which only
    # registration by a lab manager does.
    if new_role in ("patient", "physician"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Cannot switch to the {new_role} role; {new_role} accounts are created by a lab manager",
        )

    account_role = (getattr(current_user, "account_role", None) or current_user.role or "").lower()
    if account_role not in (LAB_MANAGER, "manager"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only lab manager accounts can switch roles")
    if new_role not in VALID_ROLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown role '{new_role}'")

    return TokenResponse(access_token=create_access_token(str(current_user.id), new_role))


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    current_user: User = Depends(require_role("lab_manager")),
    db: Session = Depends(get_db),
):
    """Create a new user account with a username, initial password, and role.

    Restricted to lab_manager only.
    Password is saved hashed with bcrypt and never logged or returned.
    """
    return create_user(body, db, actor_id=current_user.id)


@router.post("/signup", status_code=status.HTTP_403_FORBIDDEN)
def signup():
    """Self-registration is closed: only the lab manager creates accounts (ConOps 6.2.1).

    Kept as an endpoint so old clients get a clear answer instead of a 404.
    """
    raise HTTPException(
        status.HTTP_403_FORBIDDEN,
        "Accounts are created by the laboratory manager. Ask your lab manager for an account.",
    )


def create_user(body: RegisterRequest, db: Session, actor_id: int | None = None):
    username = body.username or (body.email.split("@")[0] if body.email else None)
    email = body.email or (f"{username}@clms.local" if username else None)

    if not username and not email:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Username or email is required")

    # Check for duplicate username
    if username:
        existing_user = db.query(User).filter(
            or_(User.username == username, User.email == username)
        ).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already exists",
            )

    if email:
        existing_email = db.query(User).filter(
            or_(User.email == email.strip().lower(), User.username == email)
        ).first()
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already exists",
            )

    if body.role == "patient" and db.get(Patient, body.patient_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Patient with ID {body.patient_id} not found")
    if body.role == "physician" and db.get(Physician, body.physician_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Physician with ID {body.physician_id} not found")

    # Hash password with bcrypt before storage
    pw_hash = password_hash.hash(body.password)

    new_user = User(
        username=username,
        email=email.strip().lower() if email else None,
        password_hash=pw_hash,
        role=body.role,
        is_locked=False,
        failed_attempts=0,
        failed_login_attempts=0,
        locked_until=None,
        # The manager chose this password; the user must replace it (ConOps 6.2.3).
        must_change_password=True,
        patient_id=body.patient_id if body.role == "patient" else None,
        physician_id=body.physician_id if body.role == "physician" else None,
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username or email already exists")
    db.refresh(new_user)

    # Keep _FAKE_USERS in sync for lookup if email is present
    if new_user.email:
        _FAKE_USERS[new_user.email] = {
            "id": new_user.id,
            "email": new_user.email,
            "role": new_user.role,
            "password_hash": new_user.password_hash,
            "failed_login_attempts": 0,
            "locked_until": None,
        }

    # Record event in activity log
    log_activity(
        db=db,
        action="user_registered",
        user_id=actor_id if actor_id is not None else new_user.id,
        resource_type="user",
        resource_id=str(new_user.id),
        details={"username": new_user.username, "email": new_user.email, "role": new_user.role, "patient_id": new_user.patient_id},
    )

    logger.info("Registered new user email=%s id=%s role=%s", new_user.email, new_user.id, new_user.role)
    return new_user


@router.get("/locked-users", response_model=list[UserResponse])
def get_locked_users(
    current_user: User = Depends(require_role("lab_manager")),
    db: Session = Depends(get_db),
):
    """List currently locked accounts for the Lab Manager's unlock dropdown."""
    current_time = now_utc()
    return db.query(User).filter(
        or_(
            (User.is_locked.is_(True) & User.locked_until.is_(None)),
            User.locked_until > current_time,
        )
    ).order_by(User.email, User.id).all()


@router.post("/unlock/{user_id}", response_model=UnlockResponse)
def unlock_user(
    user_id: int,
    current_user: User = Depends(require_role("lab_manager")),
    db: Session = Depends(get_db),
):
    """Unlock a locked account and reset failed attempts to 0.

    Restricted to lab_manager only.
    """
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )

    was_locked = is_locked(target_user)
    target_user.is_locked = False
    target_user.failed_attempts = 0
    target_user.failed_login_attempts = 0
    target_user.locked_until = None
    db.commit()
    db.refresh(target_user)
    logger.info(
        "Account unlocked user_id=%s by=%s was_locked=%s", target_user.id, current_user.id, was_locked
    )

    # Record unlock event in activity log
    log_activity(
        db=db,
        action="user_unlocked",
        user_id=current_user.id,
        resource_type="user",
        resource_id=str(target_user.id),
        details={"unlocked_user_id": target_user.id, "username": target_user.username or target_user.email},
    )

    return UnlockResponse(
        message="User account unlocked successfully",
        user_id=target_user.id,
        is_locked=False,
        failed_attempts=0,
    )


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    """Return the profile of the currently authenticated user.

    `role` is the active role; `account_role` is the account's own role (they
    differ only while a lab manager is testing as another role).
    """
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
        "account_role": getattr(current_user, "account_role", None) or current_user.role,
        "must_change_password": bool(getattr(current_user, "must_change_password", False)),
        "is_locked": current_user.is_locked,
        "failed_attempts": current_user.failed_attempts,
        "patient_id": getattr(current_user, "patient_id", None),
        "physician_id": getattr(current_user, "physician_id", None),
    }


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the password of the currently authenticated user."""
    user = current_user

    clear_expired_lock(db, user)
    if is_locked(user):
        logger.warning("Password change blocked, account locked user_id=%s", user.id)
        raise locked_error(user)

    if not verify_password(body.current_password, user.password_hash):
        count = record_failed_login(db, user)
        logger.warning("Failed password change for user_id=%s (attempts=%s)", user.id, count)
        if count >= MAX_FAILED_ATTEMPTS:
            lock_account(db, user, failed_attempts=count)
            logger.warning("Account locked user_id=%s until %s", user.id, user.locked_until)
            raise locked_error(user)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")

    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must be different from the current password")
    identifiers = {(v or "").strip().lower() for v in (user.email, user.username)} - {""}
    if body.new_password.strip().lower() in identifiers:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must not be your email or username")

    was_first_login = bool(user.must_change_password)
    user.password_hash = password_hash.hash(body.new_password)
    user.must_change_password = False
    reset_failed_logins(db, user)
    log_activity(db=db, action="password_changed", user_id=user.id, resource_type="user",
                 resource_id=str(user.id), details={"first_login": was_first_login})
    logger.info("Password changed user_id=%s", user.id)
