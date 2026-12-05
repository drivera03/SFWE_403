import unittest
from unittest.mock import patch

import test_compliance_report as fixtures
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.patient import Patient
from app.models.tests import Test as LabTest


class TestResultDelivery(unittest.TestCase):
    setUp = fixtures.TestComplianceReport.setUp
    tearDown = fixtures.TestComplianceReport.tearDown
    login = fixtures.TestComplianceReport.login

    def deliver(self, ident=2):
        return self.client.post(f"/results/{ident}/deliver")

    def test_delivery_persists_and_audits(self):
        self.session.get(Patient, 1).email = "patient@example.com"
        self.session.commit()
        response = self.deliver()
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["result_id"], 2)
        self.assertTrue(data["portal_available"])
        self.assertFalse(data["already_delivered"])
        self.assertEqual(data["email_status"], "stubbed")
        self.assertEqual(data["delivered_by_id"], 1)
        self.assertTrue(data["delivered_at"].endswith(("Z", "+00:00")))
        self.session.expire_all()
        self.assertTrue(self.session.get(LabTest, 2).portal_available)
        audit = self.session.query(ActivityLog).filter_by(action="result_delivered").one()
        self.assertEqual(audit.resource_id, "2")
        self.assertEqual(audit.user_id, 1)
        self.assertNotIn("patient@example.com", audit.details)
        test = self.client.get("/tests/2").json()
        self.assertTrue(test["portal_available"])

    def test_no_email_and_retry_are_idempotent(self):
        first = self.deliver().json()
        self.assertEqual(first["email_status"], "skipped_no_email")
        second = self.deliver().json()
        self.assertTrue(second.pop("already_delivered"))
        first.pop("already_delivered")
        self.assertEqual(first, second)
        self.assertEqual(self.session.query(ActivityLog).filter_by(action="result_delivered").count(), 1)

    def test_status_and_not_found(self):
        for ident in (1, 3):
            self.assertEqual(self.deliver(ident).status_code, 409)
            self.assertFalse(self.session.get(LabTest, ident).portal_available)
        self.assertEqual(self.deliver(999).status_code, 404)
        self.assertEqual(self.client.post("/results/not-an-id/deliver").status_code, 422)

    def test_blank_result_not_deliverable(self):
        self.session.get(LabTest, 2).result_text = "   "
        self.session.commit()
        self.assertEqual(self.deliver().status_code, 409)

    def test_numeric_zero_is_deliverable(self):
        from app.models.tests import ResultStatus
        self.session.get(LabTest, 1).status = ResultStatus.VALIDATED
        self.session.commit()
        self.assertEqual(self.deliver(1).status_code, 200)

    def test_access(self):
        from app.dependencies import get_current_user
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.deliver().status_code, 401)
        for role in ("technician", "specimen_collector", "patient", "physician", "billing", "cashier"):
            self.login(role)
            self.assertEqual(self.deliver().status_code, 403)
        for role in ("pathologist", "manager"):
            self.login(role)
            self.assertEqual(self.deliver().status_code, 200)

    def test_failure_rolls_back_portal_and_audit(self):
        with patch("app.routers.results.log_activity", side_effect=RuntimeError("audit failed")):
            with self.assertRaises(RuntimeError):
                self.deliver()
        self.session.expire_all()
        self.assertFalse(self.session.get(LabTest, 2).portal_available)
        self.assertEqual(self.session.query(ActivityLog).filter_by(action="result_delivered").count(), 0)

    def test_unchanged_result_and_name_preserve_release(self):
        from decimal import Decimal
        result = self.session.get(LabTest, 2)
        result.result_numeric = Decimal("1.2345")
        self.session.commit()
        self.assertEqual(self.deliver().status_code, 200)
        response = self.client.put("/tests/2", json={
            "result_numeric": 1.2345, "test_name": result.test_name,
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["portal_available"])
        self.assertEqual(self.session.query(ActivityLog).filter_by(action="result_delivery_revoked").count(), 0)

    def test_correction_revokes_release(self):
        self.assertEqual(self.deliver().status_code, 200)
        response = self.client.put("/tests/2", json={"result_text": "Corrected"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["portal_available"])
        self.assertIsNone(response.json()["delivered_at"])
        self.assertEqual(self.session.query(ActivityLog).filter_by(action="result_delivery_revoked").count(), 1)
        self.assertFalse(self.deliver().json()["already_delivered"])


class TestDeliverySchemaUpgrade(unittest.TestCase):
    def test_existing_test_table_gets_columns_and_defaults(self):
        from sqlalchemy import create_engine, inspect, text
        from app.main import ensure_schema_columns
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE tests (id INTEGER PRIMARY KEY)"))
            connection.execute(text("INSERT INTO tests (id) VALUES (1)"))
        with patch("app.main.engine", engine):
            ensure_schema_columns()
            ensure_schema_columns()
        columns = {column["name"] for column in inspect(engine).get_columns("tests")}
        self.assertTrue({"portal_available", "delivered_at", "delivered_by_id", "delivery_email_status"} <= columns)
        with engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT portal_available FROM tests WHERE id = 1")).scalar(), 0)
        engine.dispose()
