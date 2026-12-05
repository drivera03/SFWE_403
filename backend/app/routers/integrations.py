"""Documented stub endpoints for future EHR and accounting integration (SXFT5-228).

The request and response shapes are the integration contract (see README,
"Integration contract"). Every stub checks the role and the request body, then
returns 501 Not Implemented until the real integration is built.
"""
from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import LAB_MANAGER, require_role
from app.schemas.integration import AccountingExport, EhrOrderIn, EhrResultExport

CONTRACT_VERSION = "v0"

NOT_IMPLEMENTED_RESPONSE = {
    status.HTTP_501_NOT_IMPLEMENTED: {
        "description": "Stub only. The integration is not built yet.",
        "content": {
            "application/json": {
                "example": {
                    "detail": {
                        "status": "not_implemented",
                        "integration": "ehr",
                        "operation": "import_order",
                        "contract_version": CONTRACT_VERSION,
                    }
                }
            }
        },
    }
}

router = APIRouter(
    prefix="/integrations",
    tags=["integrations"],
    dependencies=[Depends(require_role(LAB_MANAGER))],
)


def not_implemented(integration: str, operation: str):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail={
            "status": "not_implemented",
            "integration": integration,
            "operation": operation,
            "contract_version": CONTRACT_VERSION,
        },
    )


@router.get("/status")
def integration_status():
    """Which integrations are turned on. Both are off until they are built."""
    return {
        "contract_version": CONTRACT_VERSION,
        "ehr": {"enabled": False},
        "accounting": {"enabled": False},
    }


@router.get("/ehr/patients/{patient_id}", responses=NOT_IMPLEMENTED_RESPONSE)
def ehr_get_patient(patient_id: int):
    """EHR pulls a patient's demographics and insurance from CLMS."""
    not_implemented("ehr", "get_patient")


@router.post("/ehr/orders", status_code=status.HTTP_202_ACCEPTED, responses=NOT_IMPLEMENTED_RESPONSE)
def ehr_import_order(body: EhrOrderIn):
    """EHR sends a new lab order. Will create a pending test (same rules as POST /tests)."""
    not_implemented("ehr", "import_order")


@router.post("/ehr/results", status_code=status.HTTP_202_ACCEPTED, responses=NOT_IMPLEMENTED_RESPONSE)
def ehr_export_result(body: EhrResultExport):
    """CLMS sends a validated test result back to the EHR."""
    not_implemented("ehr", "export_result")


@router.post(
    "/accounting/transactions",
    status_code=status.HTTP_202_ACCEPTED,
    responses=NOT_IMPLEMENTED_RESPONSE,
)
def accounting_export_transactions(body: AccountingExport):
    """CLMS sends purchases and refunds in a date range to the accounting system."""
    not_implemented("accounting", "export_transactions")
