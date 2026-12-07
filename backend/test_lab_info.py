"""ConOps 6.1.1: the system stores the lab's name, website, address, owner, phone and hours."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-lab-info-32chars")

import json
import unittest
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
from app.models.lab_info import LabInfo
from app.seed import DEFAULT_LAB_INFO, seed_lab_info

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
FULL = {"name": "Desert Labs", "website": "desertlabs.example", "address": "1 Sun Rd, Tucson AZ",
        "owner": "Dr. Rivera", "phone": "520-555-0199", "working_hours": "Mon-Fri 8-5"}


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestLabInfo(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def as_user(self, role):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role=role)

    def test_seed_adds_default_once(self):
        db = TestingSession()
        seed_lab_info(db)
        db.commit()
        seed_lab_info(db)
        db.commit()
        self.assertEqual(db.query(LabInfo).count(), 1)
        db.close()
        self.assertEqual(self.client.get("/lab-info").json()["name"], DEFAULT_LAB_INFO["name"])

    def test_read_is_public(self):
        self.assertEqual(self.client.get("/lab-info").status_code, 200)

    def test_manager_stores_every_field_and_change_is_logged(self):
        self.as_user("lab_manager")
        res = self.client.put("/lab-info", json=FULL)
        self.assertEqual(res.status_code, 200, res.text)
        stored = self.client.get("/lab-info").json()
        self.assertEqual({k: stored[k] for k in FULL}, {**FULL, "website": "https://desertlabs.example"})
        db = TestingSession()
        entry = db.query(ActivityLog).filter(ActivityLog.action == "lab_info_updated").one()
        self.assertEqual(json.loads(entry.details)["changed"]["name"], "Desert Labs")
        db.close()

    def test_unchanged_save_is_not_logged(self):
        self.as_user("lab_manager")
        self.client.put("/lab-info", json=FULL)
        self.client.put("/lab-info", json=FULL)
        db = TestingSession()
        self.assertEqual(db.query(ActivityLog).filter(ActivityLog.action == "lab_info_updated").count(), 1)
        db.close()

    def test_only_the_lab_manager_can_change_it(self):
        for role in ("technician", "cashier", "specimen_collector", "patient", "physician"):
            self.as_user(role)
            self.assertEqual(self.client.put("/lab-info", json=FULL).status_code, 403, role)

    def test_name_is_required(self):
        self.as_user("lab_manager")
        self.assertEqual(self.client.put("/lab-info", json={**FULL, "name": "  "}).status_code, 422)


    def test_receipt_header_shows_lab_details(self):
        from app.routers.purchases import lab_header_lines
        lines = lab_header_lines(LabInfo(**FULL))
        self.assertEqual(lines[0].strip(), "DESERT LABS")
        self.assertIn("520-555-0199", " ".join(lines))
        self.assertEqual(lab_header_lines(None), [])


if __name__ == "__main__":
    unittest.main()
