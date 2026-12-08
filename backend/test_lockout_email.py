"""ConOps 6.2.6: after 5 failed sign-ins the account is locked and an email goes to the lab manager."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-lockout-email-32chars")

import json
import smtplib
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.mailer import send_email
from app.models.activity_log import ActivityLog
from app.models.user import User
from app.security import password_hash

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
SMTP_ENV = {"SMTP_HOST": "mail.test", "SMTP_PORT": "1025", "SMTP_STARTTLS": "false"}


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestLockoutEmail(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        hashed = password_hash.hash("pw-123456")
        db.add_all([
            User(email="boss@x.com", username="boss", role="lab_manager", password_hash=hashed),
            User(email="boss2@x.com", username="boss2", role="lab_manager", password_hash=hashed),
            User(email="cash@x.com", username="cash", role="cashier", password_hash=hashed),
        ])
        db.commit()
        db.close()
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def lock_out(self):
        return [self.client.post("/auth/login", json={"email": "cash@x.com", "password": "bad"}).status_code
                for _ in range(5)]

    def lock_entry(self):
        db = TestingSession()
        entry = db.query(ActivityLog).filter(ActivityLog.action == "account_locked").one()
        db.close()
        return json.loads(entry.details)

    @patch.dict(os.environ, SMTP_ENV)
    @patch("app.mailer.smtplib.SMTP")
    def test_managers_are_emailed_when_an_account_locks(self, smtp):
        self.assertEqual(self.lock_out()[-1], 423)
        message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(sorted(message["To"].split(", ")), ["boss2@x.com", "boss@x.com"])
        self.assertIn("cash@x.com", message["Subject"])
        self.assertIn("5 failed sign-in attempts", message.get_content())
        details = self.lock_entry()
        self.assertEqual(details["email_status"], "sent")
        self.assertEqual(sorted(details["notified"]), ["boss2@x.com", "boss@x.com"])

    @patch.dict(os.environ, SMTP_ENV)
    @patch("app.mailer.smtplib.SMTP", side_effect=smtplib.SMTPConnectError(421, "down"))
    def test_mail_failure_still_locks_the_account(self, _smtp):
        self.assertEqual(self.lock_out()[-1], 423)
        self.assertEqual(self.lock_entry()["email_status"], "failed")

    @patch.dict(os.environ, {"SMTP_HOST": ""})
    def test_without_smtp_configured_nothing_is_sent(self):
        self.assertEqual(self.lock_out()[-1], 423)
        self.assertEqual(self.lock_entry()["email_status"], "skipped_not_configured")

    def test_no_recipients(self):
        self.assertEqual(send_email([], "s", "b"), "skipped_no_recipients")


if __name__ == "__main__":
    unittest.main()
