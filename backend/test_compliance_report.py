import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-testing-32charsmin")

import csv
import unittest
from datetime import datetime, timezone
from io import StringIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app.models.patient import Patient
from app.models.tests import Physician, Test as LabTest
from app.models.user import User
from app.routers.reports import COMPLIANCE_COLUMNS


class TestComplianceReport(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        def database():
            yield self.session
        app.dependency_overrides[get_db] = database
        self.login("lab_manager")
        self.client = TestClient(app)
        self.session.add_all([
            Patient(id=1, first_name="Jane, Q", last_name='Doe "J"', sex="female"),
            Physician(id=1, name="Dr Example"),
            User(id=1, username="manager", email="m@example.com", password_hash="x", role="lab_manager"),
        ])
        for ident, state, timestamp in [
            (1, "completed", datetime(2026, 12, 1, tzinfo=timezone.utc)),
            (2, "validated", datetime(2026, 12, 1, 23, 59, 59, tzinfo=timezone.utc)),
            (3, "pending", datetime(2026, 12, 1, tzinfo=timezone.utc)),
            (4, "completed", datetime(2026, 12, 2, tzinfo=timezone.utc)),
        ]:
            self.session.add(LabTest(
                id=ident, report_id=f"R{ident}", sample_id=f"S{ident}",
                report_datetime=timestamp, collection_datetime=timestamp,
                patient_id=1, physician_id=1, collected_by_id=1,
                sample_type="blood", test_name="Example test", status=state,
                result_numeric=0 if ident == 1 else None,
                result_text="=SUM(1,2)\ntext" if state != "pending" else None,
            ))
        self.session.commit()

    def login(self, role):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role=role)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def export(self, **params):
        response = self.client.get("/reports/compliance", params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response, list(csv.DictReader(StringIO(response.text)))

    def test_export_shape_values_and_headers(self):
        response, rows = self.export()
        self.assertEqual([row["report_id"] for row in rows], ["R1", "R2", "R4"])
        self.assertEqual(tuple(rows[0]), COMPLIANCE_COLUMNS)
        self.assertEqual(rows[0]["patient_first_name"], "Jane, Q")
        self.assertEqual(rows[0]["patient_last_name"], 'Doe "J"')
        self.assertEqual(rows[0]["result_numeric"], "0.0000")
        self.assertEqual(rows[0]["result_text"], "'=SUM(1,2)\ntext")
        self.assertEqual(rows[0]["patient_date_of_birth"], "")
        self.assertTrue(rows[0]["report_datetime"].endswith("+00:00"))
        self.assertIn("text/csv", response.headers["content-type"])
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_date_filters(self):
        _, rows = self.export(start_date="2026-12-01", end_date="2026-12-01")
        self.assertEqual([r["report_id"] for r in rows], ["R1", "R2"])
        self.assertEqual(len(self.export(start_date="2026-12-02")[1]), 1)
        self.assertEqual(len(self.export(end_date="2026-12-01")[1]), 2)
        self.assertEqual(len(self.export(end_date="9999-12-31")[1]), 3)

    def test_empty_export_has_headers(self):
        response, rows = self.export(start_date="2027-01-01")
        self.assertEqual(rows, [])
        self.assertEqual(next(csv.reader(StringIO(response.text))), list(COMPLIANCE_COLUMNS))

    def test_invalid_dates(self):
        for params in ({"start_date": "bad"}, {"start_date": "2026-12-02", "end_date": "2026-12-01"}):
            self.assertEqual(self.client.get("/reports/compliance", params=params).status_code, 422)

    def test_access_control(self):
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/reports/compliance").status_code, 401)
        for role in ("technician", "patient", "physician", "billing", "specimen_collector"):
            self.login(role)
            self.assertEqual(self.client.get("/reports/compliance").status_code, 403)
        self.login("manager")
        self.assertEqual(self.client.get("/reports/compliance").status_code, 200)


if __name__ == "__main__":
    unittest.main()
