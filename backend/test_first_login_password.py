"""ConOps 6.2.3: a user must create their own password the first time they sign in."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-first-login-32chars")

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


class TestFirstLoginPassword(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        db.add(User(email="boss@x.com", username="boss", role="lab_manager",
                    password_hash=password_hash.hash("boss-pass1")))
        db.commit()
        db.close()
        self.client = TestClient(app)
        boss = self.login("boss@x.com", "boss-pass1").json()["access_token"]
        res = self.client.post("/auth/register", headers=self.auth(boss), json={
            "email": "new@x.com", "username": "newtech", "password": "Temp-pass1", "role": "technician"})
        self.assertEqual(res.status_code, 201, res.text)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def login(self, email, password):
        return self.client.post("/auth/login", json={"email": email, "password": password})

    @staticmethod
    def auth(token):
        return {"Authorization": f"Bearer {token}"}

    def change(self, token, current, new):
        return self.client.post("/auth/change-password", headers=self.auth(token),
                                json={"current_password": current, "new_password": new})

    def test_new_account_must_change_password_before_anything_else(self):
        res = self.login("new@x.com", "Temp-pass1")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["must_change_password"])
        token = res.json()["access_token"]
        me = self.client.get("/auth/me", headers=self.auth(token)).json()
        self.assertTrue(me["must_change_password"])
        blocked = self.client.get("/patients", headers=self.auth(token))
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(blocked.headers.get("X-Password-Change-Required"), "true")

        self.assertEqual(self.change(token, "Temp-pass1", "My-own-pass2").status_code, 204)
        self.assertEqual(self.client.get("/patients", headers=self.auth(token)).status_code, 200)
        fresh = self.login("new@x.com", "My-own-pass2").json()
        self.assertFalse(fresh["must_change_password"])

    def test_new_password_must_be_unique_and_valid(self):
        token = self.login("new@x.com", "Temp-pass1").json()["access_token"]
        self.assertEqual(self.change(token, "Temp-pass1", "Temp-pass1").status_code, 400)  # same as temporary
        self.assertEqual(self.change(token, "Temp-pass1", "new@x.com").status_code, 400)   # their email
        self.assertEqual(self.change(token, "Temp-pass1", "short").status_code, 422)       # too short
        self.assertEqual(self.change(token, "Temp-pass1", "x" * 73).status_code, 422)      # over 72 bytes
        # Still required after the rejected attempts.
        self.assertEqual(self.client.get("/patients", headers=self.auth(token)).status_code, 403)

    def test_sign_out_is_allowed_before_changing(self):
        token = self.login("new@x.com", "Temp-pass1").json()["access_token"]
        self.assertEqual(self.client.post("/auth/logout", headers=self.auth(token)).status_code, 204)

    def test_existing_accounts_are_not_affected(self):
        res = self.login("boss@x.com", "boss-pass1").json()
        self.assertFalse(res["must_change_password"])
        self.assertEqual(self.client.get("/patients", headers=self.auth(res["access_token"])).status_code, 200)


if __name__ == "__main__":
    unittest.main()
