"""Machine output in the ConOps 6.3.5 format, and critical flagging on import.

ConOps 6.3.5: every machine writes results as plain text, one per line:
    BARCODE|Message type (Test)^Test ID^Test description|Value|Date and time
    1234|Test^B123^T3 Uptake|28|202208221340
"""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-conops-format-32chars")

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
from app.hl7_parser import parse_hl7_lite
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.notification import Notification
from app.models.patient import Patient
from app.models.tests import Physician, ResultStatus, SampleType, Test
from app.models.user import User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestConOpsParser(unittest.TestCase):
    def test_conops_examples(self):
        records = parse_hl7_lite(
            "1234|Test^B123^T3 Uptake|28|202208221340\n5678|Test^U123^Nitrite|Absent|202208221340\n")
        self.assertEqual(len(records), 2)
        first, second = records
        self.assertEqual((first.barcode, first.test_name, first.result_numeric), ("1234", "T3 Uptake", 28.0))
        self.assertEqual(first.result_datetime, datetime(2022, 8, 22, 13, 40, tzinfo=timezone.utc))
        self.assertEqual((second.barcode, second.result_text, second.result_numeric), ("5678", "Absent", None))

    def test_timestamp_with_seconds(self):
        (rec,) = parse_hl7_lite("1234|Test^B1^X|1|20220822134005")
        self.assertEqual(rec.result_datetime, datetime(2022, 8, 22, 13, 40, 5, tzinfo=timezone.utc))

    def test_not_a_timestamp_is_not_a_conops_line(self):
        self.assertEqual(parse_hl7_lite("1234|Test^B1^X|1|notadate"), [])

    def test_other_formats_still_parse(self):
        records = parse_hl7_lite("BARCODE|S-1|Glucose|95|mg/dL\nOBR|1||S-2|CBC\nOBX|1|NM|WBC||6.8|10^3/uL")
        self.assertEqual([r.barcode for r in records], ["S-1", "S-2"])


class TestConOpsImport(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        tech = User(email="t@x.com", username="t", role="technician", password_hash="x")
        doc = Physician(name="Dr. X")
        patient = Patient(first_name="Ana", last_name="Lopez")
        db.add_all([tech, doc, patient])
        db.flush()
        test = Test(report_id="R1", sample_id="S1", barcode="BC-1", patient_id=patient.id,
                    physician_id=doc.id, sample_type=SampleType.BLOOD,
                    collection_datetime=datetime(2026, 12, 1, tzinfo=timezone.utc),
                    collected_by_id=tech.id, test_name="Complete Blood Count (CBC)",
                    status=ResultStatus.PENDING)
        db.add(test)
        db.commit()
        self.test_id, self.tech_id = test.id, tech.id
        db.close()
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=self.tech_id, role="technician", email="t@x.com", username="t")
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def import_line(self, value):
        return self.client.post("/tests/hl7/import",
                                json={"raw_content": f"BC-1|Test^C1^WBC|{value}|202612011030\n"})

    def test_result_and_analyzer_time_are_stored(self):
        res = self.import_line("7.2")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["merged_count"], 1)
        db = TestingSession()
        test = db.get(Test, self.test_id)
        self.assertEqual(float(test.result_numeric), 7.2)
        self.assertEqual(test.status, ResultStatus.COMPLETED)
        received = test.results_received_datetime.replace(tzinfo=timezone.utc)
        self.assertEqual(received, datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc))
        self.assertFalse(test.is_critical)
        db.close()

    def test_critical_value_is_flagged_and_notified(self):
        res = self.import_line("60")  # WBC >= 30 is critical
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["results"][0]["is_critical"])
        db = TestingSession()
        self.assertTrue(db.get(Test, self.test_id).is_critical)
        self.assertEqual(db.query(Notification).filter(Notification.test_id == self.test_id).count(), 1)
        self.assertTrue(db.query(ActivityLog).filter(ActivityLog.action == "critical_result_flagged").count())
        db.close()


if __name__ == "__main__":
    unittest.main()
