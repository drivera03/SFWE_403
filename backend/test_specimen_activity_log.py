"""ConOps 6.3.6: the activity log records, for every test filled, the specimen
collector's name, sample number, patient name, collection date and time, type
of test, machine ID, and date and time of testing."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-specimen-log-32chars")

import json
import unittest
from datetime import date, timedelta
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
from app.models.inventory import InventoryItem
from app.models.patient import Patient
from app.models.tests import Instrument, Physician
from app.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestSpecimenActivityLog(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        collector = User(email="col@x.com", username="collector1", role="specimen_collector", password_hash="x")
        doc = Physician(name="Dr. X")
        machine = Instrument(name="Sysmex XN-1000")
        patient = Patient(first_name="Ana", last_name="Lopez")
        later = date.today() + timedelta(days=90)
        db.add_all([collector, doc, machine, patient,
                    InventoryItem(item_name="CBC Reagent Pack", quantity=5, reorder_threshold=1, expiration_date=later),
                    InventoryItem(item_name="EDTA Tube", quantity=5, reorder_threshold=1, expiration_date=later)])
        db.commit()
        self.ids = SimpleNamespace(user=collector.id, doc=doc.id, machine=machine.id, patient=patient.id)
        db.close()
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=self.ids.user, role="specimen_collector")
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def test_creation_log_has_every_required_field(self):
        res = self.client.post("/tests", json={
            "report_id": "R1", "patient_id": self.ids.patient, "physician_id": self.ids.doc,
            "sample_type": "blood", "sample_id": "S-77", "collection_datetime": "2026-12-01T09:30:00Z",
            "test_name": "CBC", "instrument_id": self.ids.machine})
        self.assertEqual(res.status_code, 201, res.text)
        db = TestingSession()
        entry = db.query(ActivityLog).filter(ActivityLog.action == "test_created").one()
        details = json.loads(entry.details)
        db.close()
        self.assertEqual(details["specimen_collector"], "collector1")
        self.assertEqual(details["sample_id"], "S-77")
        self.assertEqual(details["patient_name"], "Ana Lopez")
        self.assertTrue(details["collection_datetime"].startswith("2026-12-01T09:30"))
        self.assertEqual(details["test_name"], "CBC")
        self.assertEqual(details["instrument_id"], self.ids.machine)
        self.assertEqual(details["instrument_name"], "Sysmex XN-1000")
        self.assertIn("tested_at", details)  # filled in when the result arrives


if __name__ == "__main__":
    unittest.main()
