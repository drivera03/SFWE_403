"""Laboratory information (ConOps 6.1.1): name, website, address, owner, phone, hours.

Anyone can read it (it appears on receipts and in the app); only the lab
manager can change it, and every change is logged.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.activity_logger import log_activity
from app.database import get_db
from app.dependencies import LAB_MANAGER, require_role
from app.models.lab_info import LabInfo
from app.models.user import User
from app.schemas.lab_info import LabInfoResponse, LabInfoUpdate

router = APIRouter(prefix="/lab-info", tags=["lab-info"])

DEFAULT_LAB_NAME = "Clinical Laboratory"
FIELDS = ("name", "website", "address", "owner", "phone", "working_hours")


def get_lab_info(db: Session) -> LabInfo | None:
    return db.query(LabInfo).order_by(LabInfo.id).first()


@router.get("", response_model=LabInfoResponse)
def read_lab_info(db: Session = Depends(get_db)):
    """The laboratory's information. Public: it is printed on receipts."""
    return get_lab_info(db) or LabInfoResponse(name=DEFAULT_LAB_NAME)


@router.put("", response_model=LabInfoResponse)
def update_lab_info(
    body: LabInfoUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(LAB_MANAGER)),
):
    """Replace the laboratory's information. Lab manager only."""
    lab = get_lab_info(db)
    if lab is None:
        lab = LabInfo()
        db.add(lab)
    changed = {f: getattr(body, f) for f in FIELDS if getattr(lab, f) != getattr(body, f)}
    for field, value in changed.items():
        setattr(lab, field, value)
    lab.updated_by_id = current_user.id
    db.flush()
    if changed:
        log_activity(db=db, action="lab_info_updated", user_id=current_user.id, resource_type="lab_info",
                     resource_id=str(lab.id), details={"changed": changed}, commit=False)
    db.commit()
    db.refresh(lab)
    return lab
