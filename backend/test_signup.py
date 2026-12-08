"""Public self-signup is closed: only the lab manager creates accounts (ConOps 6.2.1)."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "signup-test-secret-key-at-least-32-characters")

import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestSignupClosed(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)
        self.payload = {"email": "new@example.com", "password": "signup-pass123"}

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def test_signup_is_refused_and_creates_no_account(self):
        for body in (self.payload, {**self.payload, "role": "lab_manager"}, {}):
            response = self.client.post("/auth/signup", json=body)
            self.assertEqual(response.status_code, 403, body)
            self.assertIn("lab manager", response.json()["detail"])
        db = TestingSession()
        self.assertEqual(db.query(User).count(), 0)
        db.close()
        self.assertEqual(self.client.post("/auth/login", json=self.payload).status_code, 401)

    def test_manager_registration_still_requires_auth(self):
        response = self.client.post("/auth/register", json={**self.payload, "role": "lab_manager"})
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
