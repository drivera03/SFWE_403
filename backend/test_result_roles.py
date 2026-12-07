"""Who may enter and validate results (ConOps section 4, Result Validation).

Results are approved first by a technician and then by a pathologist. Cashiers
and billing staff may not touch results at all.
"""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-result-roles-32chars")

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app.models.patient import Patient
from app.models.tests import Physician, ResultStatus, SampleType, Test
from app.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestResultRoles(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        user = User(email="c@x.com", username="c", role="specimen_collector", password_hash="x")
        doc = Physician(name="Dr. X")
        patient = Patient(first_name="Ana", last_name="Lopez")
        db.add_all([user, doc, patient])
        db.flush()
        test = Test(report_id="R1", sample_id="S1", patient_id=patient.id, physician_id=doc.id,
                    sample_type=SampleType.BLOOD, collection_datetime=datetime(2026, 12, 1, tzinfo=timezone.utc),
                    collected_by_id=user.id, test_name="CBC", status=ResultStatus.PENDING)
        db.add(test)
        db.commit()
        self.test_id = test.id
        db.close()
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def put(self, role, **body):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role=role)
        return self.client.put(f"/tests/{self.test_id}", json=body)

    def test_cashier_and_billing_cannot_enter_results_or_status(self):
        for role in ("cashier", "billing", "specimen_collector"):
            self.assertEqual(self.put(role, result_numeric=7).status_code, 403, role)
            self.assertEqual(self.put(role, status="completed").status_code, 403, role)

    def test_everyone_on_staff_can_still_edit_notes(self):
        for role in ("cashier", "billing", "specimen_collector"):
            self.assertEqual(self.put(role, notes=f"note by {role}").status_code, 200, role)

    def test_technician_enters_and_pathologist_validates(self):
        self.assertEqual(self.put("technician", result_numeric=7, status="completed").status_code, 200)
        self.assertEqual(self.put("technician", status="validated").status_code, 403)
        self.assertEqual(self.put("pathologist", status="validated").status_code, 200)

    def test_validated_result_can_only_be_changed_by_validators(self):
        self.put("technician", result_numeric=7, status="completed")
        self.put("pathologist", status="validated")
        self.assertEqual(self.put("technician", result_numeric=8).status_code, 403)
        self.assertEqual(self.put("lab_manager", result_numeric=8).status_code, 200)

    def test_machine_import_needs_result_entry_role(self):
        for role, code in (("cashier", 403), ("billing", 403), ("technician", 422)):
            app.dependency_overrides[get_current_user] = lambda r=role: SimpleNamespace(id=1, role=r)
            res = self.client.post("/tests/hl7/import", json={"raw_content": "nothing parseable"})
            self.assertEqual(res.status_code, code, role)


if __name__ == "__main__":
    unittest.main()
