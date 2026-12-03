import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-testing-32charsmin")

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.notification import Notification
from app.models.patient import Patient
from app.models.tests import Physician, SampleType, Test
from app.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestCriticalResultNotifications(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = TestingSession()
        users = {
            "tech1": User(username="tech1", email="tech1@example.com", role="technician", password_hash="x"),
            "tech2": User(username="tech2", email="tech2@example.com", role="lab_technician", password_hash="x"),
            "locked": User(username="locked", email="locked@example.com", role="technician",
                           password_hash="x", is_locked=True),
            "manager": User(username="mgr", email="mgr@example.com", role="lab_manager", password_hash="x"),
        }
        db.add_all(users.values())
        patient = Patient(first_name="Ana", last_name="Lopez")
        physician = Physician(name="Dr. Gregory House")
        db.add_all([patient, physician])
        db.flush()
        self.user_ids = {key: user.id for key, user in users.items()}
        self.patient_id = patient.id

        test = Test(
            report_id="RPT-1", sample_id="SMP-1", patient_id=patient.id, physician_id=physician.id,
            sample_type=SampleType.BLOOD, collection_datetime=datetime(2026, 10, 27, 9, 30, tzinfo=timezone.utc),
            collected_by_id=users["tech1"].id, test_name="Complete Blood Count (CBC)",
            units="x10^3/uL", reference_range_low=4.5, reference_range_high=11.0,
        )
        db.add(test)
        db.commit()
        self.test_id = test.id
        db.close()
        self.act_as("manager")

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def act_as(self, key):
        role = {"manager": "lab_manager", "tech2": "lab_technician"}.get(key, "technician")
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=self.user_ids[key], role=role)

    def set_result(self, value):
        r = self.client.put(f"/tests/{self.test_id}", json={"result_numeric": value})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def notifications_for(self, key):
        self.act_as(key)
        r = self.client.get("/notifications")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_flagging_notifies_every_active_technician(self):
        self.set_result(45)
        for key in ("tech1", "tech2"):
            notes = self.notifications_for(key)
            self.assertEqual(len(notes), 1)
            note = notes[0]
            self.assertEqual(note["test_id"], self.test_id)
            self.assertEqual(note["patient_id"], self.patient_id)
            self.assertEqual(note["patient_name"], "Ana Lopez")
            self.assertEqual(note["test_name"], "Complete Blood Count (CBC)")
            self.assertEqual(note["result_numeric"], 45.0)
            self.assertIn("critical high", note["message"])

    def test_locked_technicians_and_other_roles_are_not_notified(self):
        self.set_result(45)
        self.assertEqual(self.notifications_for("locked"), [])
        self.assertEqual(self.notifications_for("manager"), [])

    def test_normal_result_creates_no_notification(self):
        self.set_result(8)
        self.assertEqual(self.notifications_for("tech1"), [])

    def test_still_critical_update_does_not_duplicate(self):
        self.set_result(45)
        self.act_as("manager")
        self.set_result(50)
        self.assertEqual(len(self.notifications_for("tech1")), 1)

    def test_clearing_flag_closes_notifications(self):
        self.set_result(45)
        self.set_result(9)
        self.assertEqual(self.notifications_for("tech1"), [])
        db = TestingSession()
        try:
            self.assertEqual(db.query(Notification).filter(Notification.dismissed_at.is_(None)).count(), 0)
        finally:
            db.close()

    def test_reflagging_notifies_again(self):
        self.set_result(45)
        self.set_result(9)
        self.set_result(1.0)
        notes = self.notifications_for("tech1")
        self.assertEqual(len(notes), 1)
        self.assertIn("critical low", notes[0]["message"])

    def test_dismiss_removes_only_for_that_user_and_is_logged(self):
        self.set_result(45)
        note_id = self.notifications_for("tech1")[0]["id"]
        r = self.client.post(f"/notifications/{note_id}/dismiss")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self.notifications_for("tech1"), [])
        self.assertEqual(len(self.notifications_for("tech2")), 1)

        db = TestingSession()
        try:
            log = db.query(ActivityLog).filter(ActivityLog.action == "critical_notification_dismissed").one()
            self.assertEqual(log.user_id, self.user_ids["tech1"])
            self.assertEqual(log.resource_id, str(self.test_id))
        finally:
            db.close()

    def test_dismiss_twice_is_harmless(self):
        self.set_result(45)
        note_id = self.notifications_for("tech1")[0]["id"]
        self.assertEqual(self.client.post(f"/notifications/{note_id}/dismiss").status_code, 204)
        self.assertEqual(self.client.post(f"/notifications/{note_id}/dismiss").status_code, 204)

    def test_cannot_dismiss_someone_elses_notification(self):
        self.set_result(45)
        note_id = self.notifications_for("tech1")[0]["id"]
        self.act_as("tech2")
        self.assertEqual(self.client.post(f"/notifications/{note_id}/dismiss").status_code, 404)
        self.assertEqual(len(self.notifications_for("tech1")), 1)

    def test_dismiss_missing_notification(self):
        self.act_as("tech1")
        self.assertEqual(self.client.post("/notifications/999/dismiss").status_code, 404)

    def test_deleting_test_removes_its_notifications(self):
        self.set_result(45)
        self.act_as("manager")
        self.assertEqual(self.client.delete(f"/tests/{self.test_id}").status_code, 204)
        self.assertEqual(self.notifications_for("tech1"), [])

    def test_requires_authentication(self):
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/notifications").status_code, 401)


if __name__ == "__main__":
    unittest.main()
