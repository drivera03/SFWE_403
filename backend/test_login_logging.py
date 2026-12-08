"""ConOps 6.5.1: logins and logouts are logged (failed attempts and lockouts too)."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-login-logging-32chars")

import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.models.activity_log import ActivityLog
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


class TestLoginLogging(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        user = User(email="u@x.com", username="u", role="technician", password_hash=password_hash.hash("pw-123456"))
        db.add(user)
        db.commit()
        self.user_id = user.id
        db.close()
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def actions(self):
        db = TestingSession()
        rows = [(a.action, a.user_id) for a in db.query(ActivityLog).order_by(ActivityLog.id)]
        db.close()
        return rows

    def login(self, password):
        return self.client.post("/auth/login", json={"email": "u@x.com", "password": password})

    def test_login_and_logout_are_logged(self):
        token = self.login("pw-123456").json()["access_token"]
        res = self.client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 204)
        self.assertEqual(self.actions(), [("user_login", self.user_id), ("user_logout", self.user_id)])

    def test_failed_attempts_and_lockout_are_logged(self):
        for _ in range(5):
            self.login("wrong")
        actions = [a for a, _ in self.actions()]
        self.assertEqual(actions.count("user_login_failed"), 5)
        self.assertEqual(actions[-1], "account_locked")

    def test_unknown_email_is_not_logged(self):
        self.client.post("/auth/login", json={"email": "nobody@x.com", "password": "x"})
        self.assertEqual(self.actions(), [])

    def test_logout_requires_a_token(self):
        self.assertEqual(self.client.post("/auth/logout").status_code, 401)


if __name__ == "__main__":
    unittest.main()
