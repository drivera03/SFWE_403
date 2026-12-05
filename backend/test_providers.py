"""Tests for the provider portal: GET /providers/me/tests."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-provider-testing-32chars")

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app import models  # noqa: F401
from app.models.patient import Patient
from app.models.tests import Physician, ResultStatus, SampleType, Test

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

PROVIDER_USER_ID = 10
OTHER_PROVIDER_USER_ID = 11


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def as_user(role, user_id=PROVIDER_USER_ID):
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=user_id, email=f"{role}@clms.local", username=role, role=role
    )


class ProviderTestsEndpoint(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        as_user("physician")
        self.client = TestClient(app)
        self.db = TestingSession()

        self.me = Physician(name="Dr. Me", user_id=PROVIDER_USER_ID)
        self.colleague = Physician(name="Dr. Colleague", user_id=OTHER_PROVIDER_USER_ID)
        self.my_patient = Patient(first_name="Ada", last_name="Lovelace")
        self.shared_patient = Patient(first_name="Alan", last_name="Turing")
        self.stranger = Patient(first_name="Grace", last_name="Hopper")
        self.db.add_all([self.me, self.colleague, self.my_patient, self.shared_patient, self.stranger])
        self.db.commit()

        self.n = 0
        self.mine_old = self.add_test(self.my_patient, self.me, day=1)
        self.mine_new = self.add_test(self.my_patient, self.me, day=5, status=ResultStatus.COMPLETED)
        self.shared_mine = self.add_test(self.shared_patient, self.me, day=2)
        # Ordered by a colleague, but for a patient I also treat: visible.
        self.shared_colleague = self.add_test(self.shared_patient, self.colleague, day=3)
        # Patient I have never ordered for: never visible.
        self.stranger_test = self.add_test(self.stranger, self.colleague, day=4)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def add_test(self, patient, physician, day, status=ResultStatus.PENDING):
        self.n += 1
        test = Test(
            report_id=f"R-{self.n}", sample_id=f"S-{self.n}", patient_id=patient.id,
            physician_id=physician.id, sample_type=SampleType.BLOOD,
            collection_datetime=datetime(2026, 11, day, 9, tzinfo=timezone.utc),
            collected_by_id=1, test_name="Glucose", status=status,
            result_numeric=Decimal("95") if status != ResultStatus.PENDING else None,
        )
        self.db.add(test)
        self.db.flush()
        return test.id

    def ids(self, res):
        self.assertEqual(res.status_code, 200, res.text)
        return [t["id"] for t in res.json()]

    def test_returns_all_tests_for_my_patients_newest_first(self):
        ids = self.ids(self.client.get("/providers/me/tests"))
        self.assertEqual(ids, [self.mine_new, self.shared_colleague, self.shared_mine, self.mine_old])
        self.assertNotIn(self.stranger_test, ids)

    def test_includes_physician_details(self):
        res = self.client.get("/providers/me/tests")
        by_id = {t["id"]: t for t in res.json()}
        self.assertEqual(by_id[self.shared_colleague]["physician"]["name"], "Dr. Colleague")

    def test_filter_by_patient(self):
        ids = self.ids(self.client.get("/providers/me/tests", params={"patient_id": self.shared_patient.id}))
        self.assertEqual(ids, [self.shared_colleague, self.shared_mine])

    def test_other_patient_is_404(self):
        res = self.client.get("/providers/me/tests", params={"patient_id": self.stranger.id})
        self.assertEqual(res.status_code, 404)

    def test_filter_by_status(self):
        ids = self.ids(self.client.get("/providers/me/tests", params={"status": "completed"}))
        self.assertEqual(ids, [self.mine_new])

    def test_invalid_status_is_422(self):
        self.assertEqual(self.client.get("/providers/me/tests", params={"status": "bogus"}).status_code, 422)

    def test_other_provider_sees_only_their_patients(self):
        as_user("physician", OTHER_PROVIDER_USER_ID)
        ids = self.ids(self.client.get("/providers/me/tests"))
        self.assertEqual(set(ids), {self.shared_mine, self.shared_colleague, self.stranger_test})

    def test_provider_without_physician_profile_is_403(self):
        as_user("physician", user_id=999)
        self.assertEqual(self.client.get("/providers/me/tests").status_code, 403)

    def test_no_patients_returns_empty_list(self):
        self.db.add(Physician(name="Dr. New", user_id=12))
        self.db.commit()
        as_user("physician", user_id=12)
        self.assertEqual(self.ids(self.client.get("/providers/me/tests")), [])

    def test_lab_staff_and_patients_are_forbidden(self):
        for role in ("technician", "lab_manager", "patient"):
            as_user(role)
            self.assertEqual(self.client.get("/providers/me/tests").status_code, 403, role)


if __name__ == "__main__":
    unittest.main()
