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


class TestProviderView(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = TestingSession()
        collector = User(email="c@x.com", username="c", role="specimen_collector", password_hash="x")
        house = Physician(name="Dr. House")
        wilson = Physician(name="Dr. Wilson")
        ana = Patient(first_name="Ana", last_name="Lopez", date_of_birth=datetime(1990, 4, 12).date())
        bob = Patient(first_name="Bob", last_name="Ray")
        cy = Patient(first_name="Cy", last_name="Other")
        db.add_all([collector, house, wilson, ana, bob, cy])
        db.flush()

        now = datetime.now(timezone.utc)

        def test(n, patient, physician, status, value, name="Glucose", critical=False):
            return Test(
                report_id=f"R{n}", sample_id=f"S{n}", patient_id=patient.id, physician_id=physician.id,
                sample_type=SampleType.BLOOD, collection_datetime=now - timedelta(days=n),
                collected_by_id=collector.id, test_name=name, units="mg/dL",
                result_numeric=value, reference_range_low=70, reference_range_high=99, status=status,
                is_critical=critical, notes="internal note", insurance_policy_number="POL-1",
            )

        rows = {
            "final_high": test(1, ana, house, ResultStatus.VALIDATED, 120),
            "final_normal": test(2, ana, house, ResultStatus.VALIDATED, 85),
            "preliminary": test(3, bob, house, ResultStatus.COMPLETED, 600, critical=True),
            "pending": test(4, bob, house, ResultStatus.PENDING, None),
            "other_physician": test(5, cy, wilson, ResultStatus.VALIDATED, 90),
            "other_physician_same_patient": test(6, ana, wilson, ResultStatus.VALIDATED, 91),
        }
        db.add_all(rows.values())
        db.commit()
        self.ids = {k: v.id for k, v in rows.items()}
        self.ana_id, self.bob_id, self.cy_id = ana.id, bob.id, cy.id
        self.house_id, self.wilson_id = house.id, wilson.id
        db.close()

        self.as_user(role="physician", physician_id=self.house_id)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def as_user(self, role, physician_id=None, patient_id=None):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=99, role=role, physician_id=physician_id, patient_id=patient_id
        )

    def rows_by_id(self, **params):
        r = self.client.get("/provider/tests", params=params)
        self.assertEqual(r.status_code, 200, r.text)
        return {row["id"]: row for row in r.json()}

    def test_profile_counts(self):
        r = self.client.get("/provider/me")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["name"], "Dr. House")
        # Counts cover every test for House's patients, including Wilson's order for Ana.
        self.assertEqual(body["total_tests"], 5)
        self.assertEqual(body["final_count"], 3)
        self.assertEqual(body["preliminary_count"], 1)
        self.assertEqual(body["pending_count"], 1)
        self.assertEqual(body["abnormal_count"], 2)  # 120 and 600 are high; Wilson's 91 is normal
        self.assertEqual(body["critical_count"], 1)
        self.assertEqual(body["patient_count"], 2)

    def test_lists_all_tests_for_my_patients(self):
        ids = set(self.rows_by_id())
        expected = {self.ids[k] for k in (
            "final_high", "final_normal", "preliminary", "pending", "other_physician_same_patient",
        )}
        self.assertEqual(ids, expected)
        # Cy has never had a test ordered by House, so Cy's tests stay hidden.
        self.assertNotIn(self.ids["other_physician"], ids)

    def test_filter_by_patient_includes_other_physicians_orders(self):
        ids = set(self.rows_by_id(patient_id=self.ana_id))
        self.assertEqual(ids, {self.ids["final_high"], self.ids["final_normal"],
                               self.ids["other_physician_same_patient"]})

    def test_filter_by_someone_elses_patient_is_empty(self):
        self.assertEqual(self.rows_by_id(patient_id=self.cy_id), {})

    def test_ordered_by_me_flag(self):
        rows = self.rows_by_id()
        self.assertTrue(rows[self.ids["final_high"]]["ordered_by_me"])
        wilson_order = rows[self.ids["other_physician_same_patient"]]
        self.assertFalse(wilson_order["ordered_by_me"])
        self.assertEqual(wilson_order["physician_name"], "Dr. Wilson")

    def test_report_status_and_release(self):
        rows = self.rows_by_id()
        final = rows[self.ids["final_high"]]
        self.assertEqual(final["report_status"], "final")
        self.assertEqual(final["result_numeric"], 120)
        self.assertEqual(final["flag"], "high")
        self.assertEqual(final["patient"]["name"], "Ana Lopez")

        prelim = rows[self.ids["preliminary"]]
        self.assertEqual(prelim["report_status"], "preliminary")
        self.assertTrue(prelim["released"])
        self.assertEqual(prelim["result_numeric"], 600)
        self.assertTrue(prelim["is_critical"])
        self.assertIsNotNone(prelim["critical_reason"])

        pending = rows[self.ids["pending"]]
        self.assertEqual(pending["report_status"], "pending")
        self.assertFalse(pending["released"])
        self.assertIsNone(pending["flag"])

    def test_no_internal_fields(self):
        row = self.client.get(f"/provider/tests/{self.ids['final_high']}").json()
        for field in ("notes", "insurance_policy_number", "barcode", "collected_by_id"):
            self.assertNotIn(field, row)

    def test_patients_roster(self):
        r = self.client.get("/provider/patients")
        self.assertEqual(r.status_code, 200, r.text)
        rows = r.json()
        self.assertEqual({p["id"] for p in rows}, {self.ana_id, self.bob_id})
        # Patient with a critical result is listed first.
        self.assertEqual(rows[0]["id"], self.bob_id)
        ana = next(p for p in rows if p["id"] == self.ana_id)
        self.assertEqual(ana["test_count"], 3)  # includes Wilson's order for Ana
        self.assertEqual(ana["abnormal_count"], 1)

    def test_detail_own_order(self):
        r = self.client.get(f"/provider/tests/{self.ids['final_high']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["physician_name"], "Dr. House")

    def test_other_physicians_order_for_my_patient(self):
        r = self.client.get(f"/provider/tests/{self.ids['other_physician_same_patient']}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["ordered_by_me"])

    def test_test_for_someone_elses_patient_is_not_found(self):
        r = self.client.get(f"/provider/tests/{self.ids['other_physician']}")
        self.assertEqual(r.status_code, 404)

    def test_staff_and_patient_roles_forbidden(self):
        for role in ("technician", "lab_manager", "patient"):
            self.as_user(role=role)
            self.assertEqual(self.client.get("/provider/tests").status_code, 403, role)

    def test_unlinked_physician_forbidden(self):
        self.as_user(role="physician", physician_id=None)
        self.assertEqual(self.client.get("/provider/tests").status_code, 403)

    def test_physician_blocked_from_staff_apis(self):
        self.assertEqual(self.client.get("/tests").status_code, 403)
        self.assertEqual(self.client.get("/patients").status_code, 403)

    def test_physician_cannot_switch_roles(self):
        r = self.client.post("/auth/switch-role", json={"role": "lab_manager"})
        self.assertEqual(r.status_code, 403)

    def test_staff_cannot_switch_to_physician(self):
        self.as_user(role="technician")
        r = self.client.post("/auth/switch-role", json={"role": "physician"})
        self.assertEqual(r.status_code, 400)

    def test_register_physician_requires_physician_id(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/register", json={"email": "d@x.com", "password": "pw123456", "role": "physician"})
        self.assertEqual(r.status_code, 422)

    def test_register_physician_unknown_record(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/register", json={
            "email": "d@x.com", "password": "pw123456", "role": "physician", "physician_id": 9999,
        })
        self.assertEqual(r.status_code, 404)

    def test_register_physician_links_record(self):
        self.as_user(role="lab_manager")
        r = self.client.post("/auth/register", json={
            "email": "d@x.com", "password": "pw123456", "role": "physician", "physician_id": self.house_id,
        })
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["physician_id"], self.house_id)


class TestDemoProviderSeed(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)

    def tearDown(self):
        Base.metadata.drop_all(engine)

    def test_seed_is_idempotent(self):
        from app.seed import DEMO_PROVIDER_EMAIL, seed_demo_provider

        db = TestingSession()
        db.add_all([
            User(email="c@x.com", username="c", role="specimen_collector", password_hash="x"),
            Physician(name="Dr. Test"),
        ])
        db.commit()

        now = datetime.now(timezone.utc)
        seed_demo_provider(db, now)
        db.commit()
        user = db.query(User).filter(User.email == DEMO_PROVIDER_EMAIL).one()
        self.assertIsNotNone(user.physician_id)
        count = db.query(Test).filter(Test.physician_id == user.physician_id).count()
        self.assertGreater(count, 0)

        seed_demo_provider(db, now)
        db.commit()
        self.assertEqual(db.query(Test).filter(Test.physician_id == user.physician_id).count(), count)
        db.close()


if __name__ == "__main__":
    unittest.main()
