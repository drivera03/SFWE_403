"""The role switcher is a lab-manager testing aid and never changes stored roles (MVP2-a)."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-switch-role-32chars")

import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.security import password_hash

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestSwitchRole(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        for email, role in (("m@x.com", "lab_manager"), ("t@x.com", "technician")):
            db.add(User(email=email, username=email[0], role=role, password_hash=password_hash.hash("pw-123456")))
        db.commit()
        db.close()
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def token(self, email):
        return self.client.post("/auth/login", json={"email": email, "password": "pw-123456"}).json()["access_token"]

    def call(self, method, path, token, **kw):
        return self.client.request(method, path, headers={"Authorization": f"Bearer {token}"}, **kw)

    def stored_role(self, email):
        db = TestingSession()
        role = db.query(User).filter(User.email == email).one().role
        db.close()
        return role

    def test_technician_cannot_become_lab_manager(self):
        tok = self.token("t@x.com")
        self.assertEqual(self.call("POST", "/auth/switch-role", tok, json={"role": "lab_manager"}).status_code, 403)
        self.assertEqual(self.call("GET", "/activity-logs", tok).status_code, 403)
        self.assertEqual(self.stored_role("t@x.com"), "technician")

    def test_manager_tests_another_role_without_changing_their_account(self):
        tok = self.call("POST", "/auth/switch-role", self.token("m@x.com"),
                        json={"role": "cashier"}).json()["access_token"]
        me = self.call("GET", "/auth/me", tok).json()
        self.assertEqual((me["role"], me["account_role"]), ("cashier", "lab_manager"))
        # Acting as cashier: manager-only pages are refused...
        self.assertEqual(self.call("GET", "/activity-logs", tok).status_code, 403)
        # ...a write in that role does not save "cashier" as the account's role...
        self.call("POST", "/patients", tok, json={"first_name": "A", "last_name": "B", "date_of_birth": "1990-01-01"})
        self.assertEqual(self.stored_role("m@x.com"), "lab_manager")
        # ...and the manager can switch straight back.
        back = self.call("POST", "/auth/switch-role", tok, json={"role": "lab_manager"})
        self.assertEqual(back.status_code, 200)
        self.assertEqual(self.call("GET", "/activity-logs", back.json()["access_token"]).status_code, 200)

    def test_unknown_role_is_rejected(self):
        res = self.call("POST", "/auth/switch-role", self.token("m@x.com"), json={"role": "superuser"})
        self.assertEqual(res.status_code, 422)


if __name__ == "__main__":
    unittest.main()
