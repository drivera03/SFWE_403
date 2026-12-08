import unittest
from datetime import datetime, timezone

import test_compliance_report as fixtures
from app.dependencies import get_current_user
from app.main import app
from app.models.patient import Patient
from app.models.tests import ResultStatus, Test as LabTest
from app.models.user import User
from app.security import create_access_token


class TestPatientResults(unittest.TestCase):
    setUp = fixtures.TestComplianceReport.setUp
    tearDown = fixtures.TestComplianceReport.tearDown
    login = fixtures.TestComplianceReport.login

    def prepare(self):
        self.session.add(Patient(id=2, name="Another Patient", email="same@example.com"))
        self.session.add_all([
            User(id=2, username="patient", email="same@example.com", password_hash="x", role="patient", patient_id=1),
            User(id=3, username="other", email="other@example.com", password_hash="x", role="patient", patient_id=2),
            User(id=4, username="unlinked", email="unlinked@example.com", password_hash="x", role="patient"),
        ])
        self.session.get(Patient, 1).email = "same@example.com"
        for ident in (1, 2, 4):
            result = self.session.get(LabTest, ident)
            result.status = ResultStatus.VALIDATED
            result.portal_available = True
            result.delivered_at = datetime(2026, 12, 4, tzinfo=timezone.utc)
            result.notes = "Private internal note"
            result.insurance_policy_number = "PRIVATE"
        self.session.get(LabTest, 4).patient_id = 2
        self.session.commit()
        app.dependency_overrides.pop(get_current_user)

    def get(self, user_id=2, role="patient", **params):
        return self.client.get("/results/mine", params=params, headers={
            "Authorization": f"Bearer {create_access_token(str(user_id), role)}",
        })

    def test_ownership_and_safe_response(self):
        self.prepare()
        response = self.get(patient_id=2)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        page = response.json()
        self.assertEqual(page["total"], 2)
        self.assertEqual([r["id"] for r in page["items"]], [2, 1])
        self.assertEqual(page["items"][1]["result_numeric"], "0.0000")
        for item in page["items"]:
            self.assertTrue(item["delivered_at"].endswith(("Z", "+00:00")))
            self.assertFalse({"notes", "insurance_policy_number", "performed_by_id", "patient_id", "delivered_by_id"} & item.keys())
        self.assertEqual([r["id"] for r in self.get(3).json()["items"]], [4])

    def test_hides_unreleased_and_nonvalidated(self):
        self.prepare()
        self.session.get(LabTest, 1).portal_available = False
        self.session.get(LabTest, 2).status = ResultStatus.COMPLETED
        self.session.commit()
        self.assertEqual(self.get().json()["total"], 0)
        self.assertEqual(self.get().json()["items"], [])

    def test_pagination(self):
        self.prepare()
        page = self.get(limit=1, offset=1).json()
        self.assertEqual((page["total"], page["limit"], page["offset"]), (2, 1, 1))
        self.assertEqual(page["items"][0]["id"], 1)
        self.assertEqual(self.get(offset=20).json()["items"], [])
        for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
            self.assertEqual(self.get(**params).status_code, 422)

    def test_access_and_no_email_fallback(self):
        self.prepare()
        self.assertEqual(self.client.get("/results/mine").status_code, 401)
        self.assertEqual(self.get(4).status_code, 403)
        for role in ("lab_manager", "technician", "physician", "pathologist", "billing"):
            self.assertEqual(self.get(1, role).status_code, 403)
        self.session.get(User, 2).patient_id = None
        self.session.commit()
        self.assertEqual(self.get().status_code, 403)

    def test_manager_can_register_linked_patient(self):
        response = self.client.post("/auth/register", json={
            "username": "portal", "email": "portal@example.com", "password": "test-password",
            "role": "patient", "patient_id": 1,
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["patient_id"], 1)
        self.assertEqual(self.session.get(User, response.json()["id"]).patient_id, 1)

    def test_registration_link_validation(self):
        payload = {"username": "portal", "password": "test-password", "role": "patient", "patient_id": 999}
        self.assertEqual(self.client.post("/auth/register", json=payload).status_code, 404)
        # A patient link on a staff account is ignored rather than rejected (see test_portal.py).
        payload.update(username="portal-tech", role="technician", patient_id=1)
        response = self.client.post("/auth/register", json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["patient_id"])
        # Self-signup is closed entirely (ConOps 6.2.1), patient link or not.
        self.assertEqual(self.client.post("/auth/signup", json={
            "email": "portal@example.com", "password": "test-password", "patient_id": 1,
        }).status_code, 403)
        self.login("patient")
        self.assertEqual(self.client.post("/auth/register", json=payload).status_code, 403)

    def test_patient_cannot_use_development_role_switch(self):
        self.prepare()
        for user_id in (2, 4):
            response = self.client.post("/auth/switch-role", json={"role": "lab_manager"}, headers={
                "Authorization": f"Bearer {create_access_token(str(user_id), 'patient')}",
            })
            self.assertEqual(response.status_code, 403)

    def test_existing_user_table_schema_upgrade(self):
        from sqlalchemy import create_engine, inspect, text
        from unittest.mock import patch
        from app.main import ensure_schema_columns
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE patients (id INTEGER PRIMARY KEY)"))
            connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
            connection.execute(text("INSERT INTO users (id) VALUES (1)"))
        with patch("app.main.engine", engine):
            ensure_schema_columns()
            ensure_schema_columns()
        self.assertIn("patient_id", {column["name"] for column in inspect(engine).get_columns("users")})
        with engine.connect() as connection:
            self.assertIsNone(connection.execute(text("SELECT patient_id FROM users WHERE id = 1")).scalar())
        engine.dispose()
