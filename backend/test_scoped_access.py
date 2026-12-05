"""Patient and provider login with scoped access (own / linked records only).

Uses real signed tokens, so get_current_user and require_role run unmocked.
"""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-scoped-access-32chars")

import re
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app import models  # noqa: F401
from app.models.patient import Patient
from app.models.tests import Physician, ResultStatus, SampleType, Test
from app.models.user import User
from app.security import create_access_token, password_hash

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


# Routes a patient or physician account may call. Everything else must refuse them.
EXTERNAL_ALLOWED = {
    "/auth/login", "/auth/signup", "/auth/me", "/auth/change-password", "/auth/switch-role",
    "/notifications", "/notifications/{notification_id}/dismiss",
    "/health", "/db-check",
}
EXTERNAL_PREFIXES = ("/providers/", "/patient-portal/")


class ScopedAccessBase(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)
        self.db = TestingSession()

        self.manager = self.add_user("manager@x.com", "lab_manager")
        self.patient_user = self.add_user("pat@x.com", "patient")
        self.other_patient_user = self.add_user("pat2@x.com", "patient")
        self.doctor_user = self.add_user("doc@x.com", "physician")

        self.doctor = Physician(name="Dr. Linked", user_id=self.doctor_user.id)
        self.other_doctor = Physician(name="Dr. Other")
        self.me = Patient(first_name="Ada", last_name="Lovelace", date_of_birth=date(1990, 1, 1),
                          user_id=self.patient_user.id)
        self.other = Patient(first_name="Alan", last_name="Turing", date_of_birth=date(1980, 1, 1),
                             user_id=self.other_patient_user.id)
        self.unlinked = Patient(first_name="Grace", last_name="Hopper", date_of_birth=date(1970, 1, 1))
        self.db.add_all([self.doctor, self.other_doctor, self.me, self.other, self.unlinked])
        self.db.commit()

        self.n = 0
        self.my_pending = self.add_test(self.me, self.doctor, ResultStatus.PENDING)
        self.my_completed = self.add_test(self.me, self.doctor, ResultStatus.COMPLETED)
        self.my_validated = self.add_test(self.me, self.other_doctor, ResultStatus.VALIDATED)
        self.other_test = self.add_test(self.other, self.other_doctor, ResultStatus.VALIDATED)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def add_user(self, email, role):
        user = User(username=email.split("@")[0], email=email, role=role,
                    password_hash=password_hash.hash("changeme123"))
        self.db.add(user)
        self.db.commit()
        return user

    def add_test(self, patient, physician, status):
        self.n += 1
        has_result = status != ResultStatus.PENDING
        test = Test(
            report_id=f"R-{self.n}", sample_id=f"S-{self.n}", patient_id=patient.id,
            physician_id=physician.id, sample_type=SampleType.BLOOD,
            collection_datetime=datetime(2026, 11, self.n, 9, tzinfo=timezone.utc),
            collected_by_id=self.manager.id, test_name="Glucose", status=status,
            result_numeric=Decimal("95") if has_result else None, units="mg/dL",
            notes="internal lab note",
        )
        self.db.add(test)
        self.db.flush()
        return test.id

    def headers(self, user):
        return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role)}"}

    def get(self, path, user, **kw):
        return self.client.get(path, headers=self.headers(user), **kw)


class TestLogin(ScopedAccessBase):
    def test_patient_and_physician_can_log_in(self):
        for email, role in (("pat@x.com", "patient"), ("doc@x.com", "physician")):
            res = self.client.post("/auth/login", json={"email": email, "password": "changeme123"})
            self.assertEqual(res.status_code, 200, res.text)
            me = self.client.get("/auth/me", headers={"Authorization": f"Bearer {res.json()['access_token']}"})
            self.assertEqual(me.json()["role"], role)


class TestPatientPortal(ScopedAccessBase):
    def test_own_record(self):
        res = self.get("/patient-portal/me", self.patient_user)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["id"], self.me.id)

    def test_own_tests_only(self):
        res = self.get("/patient-portal/me/tests", self.patient_user)
        self.assertEqual(res.status_code, 200, res.text)
        ids = [t["id"] for t in res.json()]
        self.assertEqual(ids, [self.my_validated, self.my_completed, self.my_pending])
        self.assertNotIn(self.other_test, ids)

    def test_results_hidden_until_validated(self):
        by_id = {t["id"]: t for t in self.get("/patient-portal/me/tests", self.patient_user).json()}
        self.assertIsNone(by_id[self.my_completed]["result_numeric"])
        self.assertFalse(by_id[self.my_completed]["results_available"])
        self.assertEqual(by_id[self.my_validated]["result_numeric"], 95.0)
        self.assertTrue(by_id[self.my_validated]["results_available"])

    def test_no_internal_fields(self):
        test = self.get(f"/patient-portal/me/tests/{self.my_validated}", self.patient_user).json()
        for field in ("notes", "collected_by_id", "performed_by_id", "barcode", "instrument"):
            self.assertNotIn(field, test)

    def test_someone_elses_test_is_404(self):
        res = self.get(f"/patient-portal/me/tests/{self.other_test}", self.patient_user)
        self.assertEqual(res.status_code, 404)

    def test_other_patient_sees_only_theirs(self):
        ids = [t["id"] for t in self.get("/patient-portal/me/tests", self.other_patient_user).json()]
        self.assertEqual(ids, [self.other_test])

    def test_unlinked_patient_account_is_403(self):
        lonely = self.add_user("lonely@x.com", "patient")
        self.assertEqual(self.get("/patient-portal/me", lonely).status_code, 403)

    def test_staff_and_physicians_cannot_use_patient_portal(self):
        for user in (self.manager, self.doctor_user):
            self.assertEqual(self.get("/patient-portal/me", user).status_code, 403)


class TestProviderPortal(ScopedAccessBase):
    def test_lists_only_my_patients(self):
        res = self.get("/providers/me/patients", self.doctor_user)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual([p["id"] for p in res.json()], [self.me.id])

    def test_my_patient_detail(self):
        self.assertEqual(self.get(f"/providers/me/patients/{self.me.id}", self.doctor_user).status_code, 200)

    def test_other_patient_detail_is_404(self):
        for patient in (self.other, self.unlinked):
            res = self.get(f"/providers/me/patients/{patient.id}", self.doctor_user)
            self.assertEqual(res.status_code, 404)

    def test_tests_for_my_patients_include_other_doctors_orders(self):
        ids = {t["id"] for t in self.get("/providers/me/tests", self.doctor_user).json()}
        self.assertEqual(ids, {self.my_pending, self.my_completed, self.my_validated})

    def test_single_test(self):
        self.assertEqual(self.get(f"/providers/me/tests/{self.my_validated}", self.doctor_user).status_code, 200)
        self.assertEqual(self.get(f"/providers/me/tests/{self.other_test}", self.doctor_user).status_code, 404)

    def test_patients_cannot_use_provider_portal(self):
        self.assertEqual(self.get("/providers/me/patients", self.patient_user).status_code, 403)


class TestStaffRoutesClosedToExternalAccounts(ScopedAccessBase):
    """Every route outside the allow-list must refuse patient and physician tokens."""

    def staff_routes(self):
        # The OpenAPI schema lists every endpoint, including nested routers.
        app.openapi_schema = None
        for route_path, operations in app.openapi()["paths"].items():
            if route_path in EXTERNAL_ALLOWED or route_path.startswith(EXTERNAL_PREFIXES):
                continue
            path = re.sub(r"\{[^}]+\}", "1", route_path)
            for method in operations:
                yield method.upper(), path

    def test_every_staff_route_refuses_external_roles(self):
        routes = list(self.staff_routes())
        self.assertGreater(len(routes), 30)
        for user in (self.patient_user, self.doctor_user):
            for method, path in routes:
                with self.subTest(role=user.role, method=method, path=path):
                    res = self.client.request(method, path, headers=self.headers(user), json={})
                    self.assertEqual(res.status_code, 403, res.text)


class TestSwitchRole(ScopedAccessBase):
    def switch(self, user, role):
        return self.client.post("/auth/switch-role", json={"role": role}, headers=self.headers(user))

    def test_external_accounts_cannot_switch(self):
        for user in (self.patient_user, self.doctor_user):
            self.assertEqual(self.switch(user, "lab_manager").status_code, 403)
            self.db.refresh(user)
            self.assertIn(user.role, ("patient", "physician"))

    def test_staff_cannot_switch_into_external_roles(self):
        for role in ("patient", "physician", " Patient "):
            self.assertEqual(self.switch(self.manager, role).status_code, 403)

    def test_staff_can_still_switch_between_staff_roles(self):
        self.assertEqual(self.switch(self.manager, "technician").status_code, 200)


class TestRegisterLinkedAccounts(ScopedAccessBase):
    def register(self, **body):
        body.setdefault("password", "Password123!")
        return self.client.post("/auth/register", json=body, headers=self.headers(self.manager))

    def test_patient_account_links_to_patient(self):
        res = self.register(username="grace", role="patient", patient_id=self.unlinked.id)
        self.assertEqual(res.status_code, 201, res.text)
        self.db.refresh(self.unlinked)
        self.assertEqual(self.unlinked.user_id, res.json()["id"])

    def test_physician_account_links_to_physician(self):
        res = self.register(username="other_doc", role="physician", physician_id=self.other_doctor.id)
        self.assertEqual(res.status_code, 201, res.text)
        self.db.refresh(self.other_doctor)
        self.assertEqual(self.other_doctor.user_id, res.json()["id"])

    def test_link_required(self):
        self.assertEqual(self.register(username="a", role="patient").status_code, 422)
        self.assertEqual(self.register(username="b", role="physician").status_code, 422)

    def test_link_must_match_role(self):
        self.assertEqual(self.register(username="c", role="technician", patient_id=self.unlinked.id).status_code, 422)
        self.assertEqual(self.register(username="d", role="patient", physician_id=self.other_doctor.id).status_code, 422)

    def test_missing_record_is_404(self):
        self.assertEqual(self.register(username="e", role="patient", patient_id=9999).status_code, 404)

    def test_already_linked_record_is_409_and_no_user_created(self):
        res = self.register(username="f", role="patient", patient_id=self.me.id)
        self.assertEqual(res.status_code, 409)
        self.assertIsNone(self.db.query(User).filter(User.username == "f").first())


if __name__ == "__main__":
    unittest.main()
