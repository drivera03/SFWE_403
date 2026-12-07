import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-testing-32charsmin")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (registers tables)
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


class TestPatientPortal(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = TestingSession()
        collector = User(email="c@x.com", username="c", role="specimen_collector", password_hash="x")
        physician = Physician(name="Dr. Test")
        ana = Patient(first_name="Ana", last_name="Lopez", date_of_birth=datetime(1990, 4, 12).date())
        bob = Patient(first_name="Bob", last_name="Ray")
        db.add_all([collector, physician, ana, bob])
        db.flush()

        now = datetime.now(timezone.utc)

        def test(n, patient, status, value, low=70, high=99):
            return Test(
                report_id=f"R{n}", sample_id=f"S{n}", patient_id=patient.id, physician_id=physician.id,
                sample_type=SampleType.BLOOD, collection_datetime=now - timedelta(days=n),
                collected_by_id=collector.id, test_name="Glucose", units="mg/dL",
                result_numeric=value, reference_range_low=low, reference_range_high=high, status=status,
            )

        self.validated_high = test(1, ana, ResultStatus.VALIDATED, 120)
        self.validated_normal = test(2, ana, ResultStatus.VALIDATED, 85)
        self.completed = test(3, ana, ResultStatus.COMPLETED, 95)
        self.pending = test(4, ana, ResultStatus.PENDING, None)
        self.other = test(5, bob, ResultStatus.VALIDATED, 90)
        db.add_all([self.validated_high, self.validated_normal, self.completed, self.pending, self.other])
        db.commit()
        self.ana_id, self.bob_id = ana.id, bob.id
        self.ids = {k: getattr(self, k).id for k in ("validated_high", "validated_normal", "completed", "pending", "other")}
        db.close()

        self.as_user(role="patient", patient_id=self.ana_id)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def as_user(self, role, patient_id=None):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=99, role=role, patient_id=patient_id)

    def test_profile(self):
        r = self.client.get("/portal/me")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["last_name"], "Lopez")

    def test_lists_only_own_results(self):
        r = self.client.get("/portal/results")
        self.assertEqual(r.status_code, 200)
        ids = {row["id"] for row in r.json()}
        self.assertEqual(ids, {self.ids[k] for k in ("validated_high", "validated_normal", "completed", "pending")})

    def test_unvalidated_values_are_withheld(self):
        rows = {row["id"]: row for row in self.client.get("/portal/results").json()}
        for key in ("completed", "pending"):
            row = rows[self.ids[key]]
            self.assertFalse(row["released"])
            self.assertIsNone(row["result_numeric"])
            self.assertIsNone(row["flag"])

    def test_validated_values_and_flags(self):
        rows = {row["id"]: row for row in self.client.get("/portal/results").json()}
        high = rows[self.ids["validated_high"]]
        self.assertTrue(high["released"])
        self.assertEqual(high["result_numeric"], 120)
        self.assertEqual(high["flag"], "high")
        self.assertEqual(rows[self.ids["validated_normal"]]["flag"], "normal")

    def test_no_internal_fields(self):
        row = self.client.get("/portal/results").json()[0]
        for field in ("notes", "insurance_policy_number", "barcode", "collected_by_id"):
            self.assertNotIn(field, row)

    def test_detail_own_result(self):
        r = self.client.get(f"/portal/results/{self.ids['validated_high']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["physician_name"], "Dr. Test")

    def test_other_patients_result_is_not_found(self):
        r = self.client.get(f"/portal/results/{self.ids['other']}")
        self.assertEqual(r.status_code, 404)

    def test_staff_role_forbidden(self):
        self.as_user(role="technician")
        self.assertEqual(self.client.get("/portal/results").status_code, 403)

    def test_unlinked_patient_forbidden(self):
        self.as_user(role="patient", patient_id=None)
        self.assertEqual(self.client.get("/portal/results").status_code, 403)

    def test_patient_blocked_from_staff_api(self):
        self.assertEqual(self.client.get("/tests", params={"patient_id": self.ana_id}).status_code, 403)

    def test_register_patient_requires_patient_id(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/register", json={"email": "p@x.com", "password": "pw123456", "role": "patient"})
        self.assertEqual(r.status_code, 422)

    def test_register_patient_links_record(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/register", json={
            "email": "p@x.com", "password": "pw123456", "role": "patient", "patient_id": self.ana_id,
        })
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["patient_id"], self.ana_id)

    def test_register_staff_ignores_stray_patient_id(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/register", json={
            "email": "t@x.com", "password": "pw123456", "role": "technician", "patient_id": 12345,
        })
        self.assertEqual(r.status_code, 201, r.text)
        self.assertIsNone(r.json()["patient_id"])

    def test_patient_cannot_switch_to_staff_role(self):
        r = self.client.post("/auth/switch-role", json={"role": "lab_manager"})
        self.assertEqual(r.status_code, 403)

    def test_staff_cannot_switch_to_patient_role(self):
        self.as_user(role="technician")
        r = self.client.post("/auth/switch-role", json={"role": "patient"})
        self.assertEqual(r.status_code, 400)

    def test_lab_manager_can_still_switch_between_staff_roles(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/switch-role", json={"role": "pathologist"})
        self.assertEqual(r.status_code, 200)

    def test_other_staff_cannot_switch_roles(self):
        # Otherwise any technician could grant themselves lab-manager access.
        self.as_user(role="technician")
        r = self.client.post("/auth/switch-role", json={"role": "lab_manager"})
        self.assertEqual(r.status_code, 403)


class TestDemoPortalSeed(unittest.TestCase):
    """The demo patient seed completes a partly seeded database."""

    def setUp(self):
        Base.metadata.create_all(engine)

    def tearDown(self):
        Base.metadata.drop_all(engine)

    def test_seed_adds_results_when_login_already_exists(self):
        from app.seed import DEMO_PATIENT_EMAIL, seed_demo_patient_portal

        db = TestingSession()
        db.add_all([
            User(email="c@x.com", username="c", role="specimen_collector", password_hash="x"),
            Physician(name="Dr. Test"),
            User(email=DEMO_PATIENT_EMAIL, username="patient", role="patient", password_hash="x"),
        ])
        db.commit()

        seed_demo_patient_portal(db, datetime.now(timezone.utc))
        db.commit()
        user = db.query(User).filter(User.email == DEMO_PATIENT_EMAIL).one()
        self.assertIsNotNone(user.patient_id)
        count = db.query(Test).filter(Test.patient_id == user.patient_id).count()
        self.assertGreater(count, 0)

        # Running again adds nothing.
        seed_demo_patient_portal(db, datetime.now(timezone.utc))
        db.commit()
        self.assertEqual(db.query(Test).filter(Test.patient_id == user.patient_id).count(), count)
        db.close()


if __name__ == "__main__":
    unittest.main()
