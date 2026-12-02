"""Tests for purchases and receipts (SXFT5-205 to SXFT5-209, SXFT5-215)."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-purchase-testing-32chars")

import json
import unittest
from types import SimpleNamespace
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.dependencies import BILLING_ROLES, get_current_user
from app.main import app
from app import models  # noqa: F401
from app.models.activity_log import ActivityLog
from app.models.patient import Patient
from app.models.purchase import Purchase
from app.models.tests import Physician, Test

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
# A real 1x1 PNG, standing in for a drawn signature from the checkout pad.
SIGNATURE_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestPurchaseAndReceiptQA(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        # Set default active user as Cashier
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=6,
            email="cashier@clms.local",
            username="cashier",
            role="cashier",
        )
        self.client = TestClient(app)

        db = TestingSession()
        patient = Patient(first_name="Miles", last_name="Davis", date_of_birth=None)
        db.add(patient)
        db.commit()
        self.patient_id = patient.id
        db.close()

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def test_complete_purchase_end_to_end_and_generates_receipt(self):
        """QA Ticket SXFT5-215: Complete a purchase end-to-end and confirm the receipt generates."""
        payload = {
            "patient_id": self.patient_id,
            "payment_method": "credit_card",
            "items": [
                {"description": "Lipid Panel Test", "amount": 75.00, "test_id": 101},
                {"description": "Venipuncture Blood Draw", "amount": 25.50, "test_id": None},
            ],
            "notes": "Patient presented insurance co-pay authorization.",
            "signature_confirmed": True,
            "signature_name": "Miles Davis",
            "signature_image": SIGNATURE_PNG,
        }

        # 1. Complete point-of-sale purchase
        res = self.client.post("/purchases", json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.json()

        # 2. Confirm receipt identifiers and structure
        purchase_id = data["id"]
        receipt_number = data["receipt_number"]
        self.assertTrue(receipt_number.startswith("RCP-"))
        self.assertEqual(data["total"], 100.50)
        self.assertEqual(data["payment_method"], "credit_card")
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["patient_name"], "Miles Davis")
        self.assertEqual(len(data["items"]), 2)

        # 3. Confirm human-readable formatted receipt was generated
        receipt_text = data["formatted_receipt"]
        self.assertIn("CLMS CLINICAL LABORATORY RECEIPT", receipt_text)
        self.assertIn(receipt_number, receipt_text)
        self.assertIn("Miles Davis", receipt_text)
        self.assertIn("Lipid Panel Test", receipt_text)
        self.assertIn("Venipuncture Blood Draw", receipt_text)
        self.assertIn("100.50", receipt_text)
        self.assertIn("CREDIT_CARD", receipt_text)

        # 4. Confirm receipt can be retrieved via GET endpoint
        get_res = self.client.get(f"/purchases/{purchase_id}/receipt")
        self.assertEqual(get_res.status_code, 200)
        get_data = get_res.json()
        self.assertEqual(get_data["receipt_number"], receipt_number)
        self.assertEqual(get_data["total"], 100.50)

        # 5. Confirm activity log audit was written automatically
        db = TestingSession()
        logs = db.query(ActivityLog).filter(
            ActivityLog.action == "purchase_completed",
            ActivityLog.resource_id == str(purchase_id),
        ).all()
        self.assertEqual(len(logs), 1)
        log = logs[0]
        self.assertEqual(log.user_id, 6)
        self.assertEqual(log.resource_type, "purchase")

        details = json.loads(log.details) if isinstance(log.details, str) else log.details
        self.assertEqual(float(details["total"]), 100.50)
        self.assertEqual(details["payment_method"], "credit_card")
        self.assertEqual(details["patient_id"], self.patient_id)
        self.assertIn(101, details["test_ids"])
        self.assertEqual(details["receipt_number"], receipt_number)
        db.close()

    def test_walk_in_purchase_without_patient(self):
        """Purchase for walk-in self-pay client generates valid receipt."""
        payload = {
            "patient_id": None,
            "payment_method": "cash",
            "items": [
                {"description": "Rapid Strep Test", "amount": 35.00},
            ],
            "signature_confirmed": True,
            "signature_name": "Walk-In Customer",
            "signature_image": SIGNATURE_PNG,
        }
        res = self.client.post("/purchases", json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertIsNone(data["patient_id"])
        self.assertIn("Walk-In", data["formatted_receipt"])
        self.assertEqual(data["total"], 35.00)

    def test_unauthorized_role_blocked_from_purchases(self):
        """Technician or pathologist cannot process cashier point-of-sale purchases."""
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=9, email="tech@clms.local", username="tech", role="technician"
        )
        payload = {
            "payment_method": "cash",
            "items": [{"description": "Lab Panel", "amount": 50.00}],
            "signature_confirmed": True,
            "signature_name": "Someone",
            "signature_image": SIGNATURE_PNG,
        }
        res = self.client.post("/purchases", json=payload)
        self.assertEqual(res.status_code, 403)

    def test_billing_and_manager_roles_authorized(self):
        """Both billing role and lab_manager can process and view purchases."""
        for role_name in ("billing", "lab_manager", "manager"):
            app.dependency_overrides[get_current_user] = lambda r=role_name: SimpleNamespace(
                id=12, email=f"{r}@clms.local", username=r, role=r
            )
            res = self.client.post("/purchases", json={
                "payment_method": "cash",
                "items": [{"description": "Test Panel", "amount": 60.00}],
                "signature_confirmed": True,
                "signature_name": "Test Customer",
                "signature_image": SIGNATURE_PNG,
            })
            self.assertEqual(res.status_code, 201, f"Role {role_name} should be authorized")

    # ---- helpers for the tests below ----
    def _payload(self, **changes):
        payload = {
            "patient_id": self.patient_id,
            "payment_method": "cash",
            "items": [{"description": "CBC", "amount": 45.00}],
            "signature_confirmed": True,
            "signature_name": "Miles Davis",
            "signature_image": SIGNATURE_PNG,
        }
        payload.update(changes)
        return payload

    # ---- SXFT5-205: purchases table + migration ----
    def test_migration_creates_table_and_adds_signature_columns(self):
        from sqlalchemy import inspect, text
        from app.migrate_purchases import migrate_purchases

        mig_engine = create_engine("sqlite://", poolclass=StaticPool)
        Base.metadata.create_all(mig_engine, tables=[Patient.__table__, models.User.__table__])
        # An old purchases table without the signature columns
        with mig_engine.begin() as conn:
            conn.execute(text("CREATE TABLE purchases (id INTEGER PRIMARY KEY, receipt_number VARCHAR(50))"))

        migrate_purchases(mig_engine)
        migrate_purchases(mig_engine)  # running twice is safe

        columns = {c["name"] for c in inspect(mig_engine).get_columns("purchases")}
        self.assertTrue({"signature_confirmed", "signature_name", "signed_at", "signature_image"} <= columns)

    def test_migration_creates_purchases_table_when_missing(self):
        from sqlalchemy import inspect
        from app.migrate_purchases import migrate_purchases

        mig_engine = create_engine("sqlite://", poolclass=StaticPool)
        Base.metadata.create_all(mig_engine, tables=[Patient.__table__, models.User.__table__])
        migrate_purchases(mig_engine)
        self.assertTrue(inspect(mig_engine).has_table("purchases"))

    # ---- SXFT5-206: POST /purchases ----
    def test_total_comes_from_line_items(self):
        res = self.client.post("/purchases", json=self._payload(
            items=[{"description": "A", "amount": 10.25}, {"description": "B", "amount": 4.75}],
        ))
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["total"], 15.00)

    def test_wrong_total_rejected(self):
        res = self.client.post("/purchases", json=self._payload(total=1.00))
        self.assertEqual(res.status_code, 400)
        db = TestingSession()
        self.assertEqual(db.query(Purchase).count(), 0)
        db.close()

    def test_unknown_patient_returns_404(self):
        res = self.client.post("/purchases", json=self._payload(patient_id=9999))
        self.assertEqual(res.status_code, 404)

    def test_empty_items_rejected(self):
        res = self.client.post("/purchases", json=self._payload(items=[]))
        self.assertEqual(res.status_code, 422)

    # ---- SXFT5-207: payment types ----
    def test_cash_debit_and_credit_accepted(self):
        for method in ("cash", "debit_card", "credit_card", "CASH"):
            res = self.client.post("/purchases", json=self._payload(payment_method=method))
            self.assertEqual(res.status_code, 201, method)
            self.assertEqual(res.json()["payment_method"], method.lower())

    def test_other_payment_types_rejected(self):
        for method in ("insurance", "check", "bitcoin", ""):
            res = self.client.post("/purchases", json=self._payload(payment_method=method))
            self.assertEqual(res.status_code, 422, method)

    # ---- SXFT5-208: signature confirmation ----
    def test_signature_is_stored_on_purchase(self):
        res = self.client.post("/purchases", json=self._payload(signature_name="  Miles Davis  "))
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertTrue(data["signature_confirmed"])
        self.assertEqual(data["signature_name"], "Miles Davis")
        self.assertIsNotNone(data["signed_at"])
        self.assertIn("Signed By:      Miles Davis", data["formatted_receipt"])

        db = TestingSession()
        purchase = db.get(Purchase, data["id"])
        self.assertTrue(purchase.signature_confirmed)
        self.assertEqual(purchase.signature_name, "Miles Davis")
        self.assertIsNotNone(purchase.signed_at)
        db.close()

    def test_unconfirmed_signature_rejected(self):
        res = self.client.post("/purchases", json=self._payload(signature_confirmed=False))
        self.assertEqual(res.status_code, 400)
        db = TestingSession()
        self.assertEqual(db.query(Purchase).count(), 0)
        db.close()

    def test_missing_or_blank_signature_rejected(self):
        payload = self._payload()
        del payload["signature_name"]
        self.assertEqual(self.client.post("/purchases", json=payload).status_code, 422)
        res = self.client.post("/purchases", json=self._payload(signature_name="   "))
        self.assertEqual(res.status_code, 422)

    # ---- Signature capture: drawn signature image ----
    def test_signature_image_is_stored_and_returned(self):
        res = self.client.post("/purchases", json=self._payload())
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["signature_image"], SIGNATURE_PNG)
        self.assertIn("(signature on file)", data["formatted_receipt"])

        receipt = self.client.get(f"/purchases/{data['id']}/receipt").json()
        self.assertEqual(receipt["signature_image"], SIGNATURE_PNG)

        db = TestingSession()
        self.assertEqual(db.get(Purchase, data["id"]).signature_image, SIGNATURE_PNG)
        db.close()

    def test_missing_signature_image_rejected(self):
        payload = self._payload()
        del payload["signature_image"]
        self.assertEqual(self.client.post("/purchases", json=payload).status_code, 422)

    def test_invalid_signature_image_rejected(self):
        bad_values = (
            "",
            "not-a-data-url",
            "data:image/jpeg;base64,/9j/4AAQSkZJRg==",
            "data:image/png;base64,!!!not base64!!!",
            "data:image/png;base64,aGVsbG8gd29ybGQ=",  # valid base64, but not a PNG
        )
        for value in bad_values:
            res = self.client.post("/purchases", json=self._payload(signature_image=value))
            self.assertEqual(res.status_code, 422, value)
        db = TestingSession()
        self.assertEqual(db.query(Purchase).count(), 0)
        db.close()

    def test_oversized_signature_image_rejected(self):
        import base64
        huge = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * (400 * 1024)).decode()
        res = self.client.post("/purchases", json=self._payload(signature_image="data:image/png;base64," + huge))
        self.assertEqual(res.status_code, 422)

    # ---- SXFT5-209: GET /purchases/{id}/receipt ----
    def test_receipt_endpoint_returns_saved_receipt(self):
        created = self.client.post("/purchases", json=self._payload()).json()
        res = self.client.get(f"/purchases/{created['id']}/receipt")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["receipt_number"], created["receipt_number"])
        self.assertEqual(data["patient_name"], "Miles Davis")
        self.assertEqual(data["signature_name"], "Miles Davis")
        self.assertIn(created["receipt_number"], data["formatted_receipt"])
        self.assertIn("Signed By:      Miles Davis", data["formatted_receipt"])
        self.assertIn("45.00", data["formatted_receipt"])

    def test_receipt_for_missing_purchase_returns_404(self):
        res = self.client.get("/purchases/9999/receipt")
        self.assertEqual(res.status_code, 404)

    # ---- RBAC matrix: billing endpoints (cashier access) ----
    def _as_role(self, role):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=20, email=f"{role}@clms.local", username=role, role=role
        )

    def _billing_requests(self, purchase_id):
        return [
            ("POST /purchases", lambda: self.client.post("/purchases", json=self._payload())),
            ("GET /purchases", lambda: self.client.get("/purchases")),
            ("GET /purchases/{id}", lambda: self.client.get(f"/purchases/{purchase_id}")),
            ("GET /purchases/{id}/receipt", lambda: self.client.get(f"/purchases/{purchase_id}/receipt")),
        ]

    def test_rbac_matrix_includes_cashier_for_billing(self):
        self.assertIn("cashier", BILLING_ROLES)

    def test_billing_roles_can_access_every_billing_endpoint(self):
        purchase_id = self.client.post("/purchases", json=self._payload()).json()["id"]
        for role in BILLING_ROLES:
            self._as_role(role)
            for name, call in self._billing_requests(purchase_id):
                res = call()
                self.assertIn(res.status_code, (200, 201), f"{role} should access {name}")

    def test_non_billing_roles_blocked_from_every_billing_endpoint(self):
        purchase_id = self.client.post("/purchases", json=self._payload()).json()["id"]
        for role in ("technician", "lab_technician", "pathologist", "specimen_collector"):
            self._as_role(role)
            for name, call in self._billing_requests(purchase_id):
                self.assertEqual(call().status_code, 403, f"{role} should be blocked from {name}")

    def test_receipt_blocked_for_unauthorized_role(self):
        created = self.client.post("/purchases", json=self._payload()).json()
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=9, email="tech@clms.local", username="tech", role="technician"
        )
        res = self.client.get(f"/purchases/{created['id']}/receipt")
        self.assertEqual(res.status_code, 403)


if __name__ == "__main__":
    unittest.main()