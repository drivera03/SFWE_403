"""Every lab-staff endpoint must refuse patient and physician accounts.

Walks the whole API (from the OpenAPI schema, so new endpoints are covered
automatically) with real signed patient and physician tokens and expects 403
from everything outside the allow-list below. If you add an endpoint that
patients or providers are meant to use, add it to the allow-list.
"""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-external-scope-32chars")

import re
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (registers tables)
from app.database import Base, get_db
from app.main import app
from app.models.patient import Patient
from app.models.tests import Physician
from app.models.user import User
from app.security import create_access_token

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


# Endpoints a patient or physician account may call.
EXTERNAL_ALLOWED = {
    "/auth/login", "/auth/logout", "/auth/signup", "/auth/me", "/auth/change-password",
    "/auth/switch-role",
    "/notifications", "/notifications/{notification_id}/dismiss",
    "/results/mine",
    "/lab-info",  # GET is public; PUT is lab-manager only (test_lab_info.py)
    "/health", "/db-check",
}
EXTERNAL_PREFIXES = ("/portal/", "/provider/")


class TestStaffEndpointsRefuseExternalAccounts(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = TestingSession()
        patient = Patient(first_name="Ana", last_name="Lopez")
        physician = Physician(name="Dr. Test")
        db.add_all([patient, physician])
        db.flush()
        self.patient_user = User(email="p@x.com", username="p", role="patient",
                                 password_hash="x", patient_id=patient.id)
        self.physician_user = User(email="d@x.com", username="d", role="physician",
                                   password_hash="x", physician_id=physician.id)
        db.add_all([self.patient_user, self.physician_user])
        db.commit()
        self.accounts = [(u.role, u.id) for u in (self.patient_user, self.physician_user)]
        db.close()

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def staff_routes(self):
        app.openapi_schema = None
        for route_path, operations in app.openapi()["paths"].items():
            if route_path in EXTERNAL_ALLOWED or route_path.startswith(EXTERNAL_PREFIXES):
                continue
            path = re.sub(r"\{[^}]+\}", "1", route_path)
            for method in operations:
                yield method.upper(), path

    def test_every_staff_endpoint_refuses_patient_and_physician(self):
        routes = list(self.staff_routes())
        self.assertGreater(len(routes), 30)
        for role, user_id in self.accounts:
            headers = {"Authorization": f"Bearer {create_access_token(str(user_id), role)}"}
            for method, path in routes:
                with self.subTest(role=role, method=method, path=path):
                    res = self.client.request(method, path, headers=headers, json={})
                    self.assertEqual(res.status_code, 403, res.text)


if __name__ == "__main__":
    unittest.main()
