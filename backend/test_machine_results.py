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
from app.machine_results import record_import_failures
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.machine_result import MachineResultFailure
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


def record(barcode, test_name="Complete Blood Count (CBC)", value=7.2, units="x10^3/uL"):
    # Same shape as HL7ResultRecord on main
    return SimpleNamespace(barcode=barcode, test_name=test_name, result_numeric=value, result_text=None,
                           units=units, raw_line=f"BARCODE|{barcode}|{test_name}|{value}|{units}")


class MachineResultTestCase(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = TestingSession()
        tech = User(username="tech1", email="tech1@example.com", role="technician", password_hash="x")
        patient = Patient(first_name="Ana", last_name="Lopez")
        physician = Physician(name="Dr. Gregory House")
        db.add_all([tech, patient, physician])
        db.flush()
        test = Test(
            report_id="RPT-1", sample_id="SMP-1", patient_id=patient.id, physician_id=physician.id,
            sample_type=SampleType.BLOOD, collection_datetime=datetime(2026, 10, 27, 9, 30, tzinfo=timezone.utc),
            collected_by_id=tech.id, test_name="Complete Blood Count (CBC)",
        )
        db.add(test)
        db.commit()
        self.tech_id, self.test_id, self.patient_id = tech.id, test.id, patient.id
        db.close()
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=self.tech_id, role="technician")

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def import_summary(self):
        """Store failures from a summary shaped like merge_hl7_results() on main."""
        records = [record("SMP-1"), record("BC-404", value=99.0), record("SMP-1", value=8.0)]
        results = [
            {"barcode": "SMP-1", "test_id": self.test_id, "test_name": "Complete Blood Count (CBC)",
             "status": "merged", "result_numeric": 7.2},
            {"barcode": "SMP-1", "status": "duplicate",
             "message": "Barcode 'SMP-1' duplicated within the same HL7 batch; subsequent record skipped."},
            {"barcode": "BC-404", "status": "unmatched",
             "message": "No active test order found matching barcode or sample ID 'BC-404'."},
        ]
        db = TestingSession()
        try:
            added = record_import_failures(db, results, records, self.tech_id, batch_id="batch-1")
            db.commit()
            return [f.id for f in added]
        finally:
            db.close()


class TestRecordImportFailures(MachineResultTestCase):
    def test_stores_only_unmatched_and_duplicates_with_analyzer_values(self):
        self.import_summary()
        db = TestingSession()
        try:
            rows = {f.reason: f for f in db.query(MachineResultFailure).all()}
        finally:
            db.close()
        self.assertEqual(set(rows), {"unmatched", "duplicate"})

        unmatched = rows["unmatched"]
        self.assertEqual(unmatched.barcode, "BC-404")
        self.assertEqual(float(unmatched.result_numeric), 99.0)
        self.assertEqual(unmatched.raw_line, "BARCODE|BC-404|Complete Blood Count (CBC)|99.0|x10^3/uL")
        self.assertEqual(unmatched.import_batch_id, "batch-1")
        self.assertEqual(unmatched.imported_by_id, self.tech_id)

        # The merged SMP-1 record is skipped, so the duplicate pairs with the second SMP-1 record
        self.assertEqual(float(rows["duplicate"].result_numeric), 8.0)

    def test_duplicate_of_existing_test_links_to_it(self):
        db = TestingSession()
        try:
            record_import_failures(
                db,
                [{"barcode": "SMP-1", "test_id": self.test_id, "status": "duplicate", "message": "Already completed."}],
                [record("SMP-1")],
                self.tech_id,
            )
            db.commit()
            failure = db.query(MachineResultFailure).one()
            self.assertEqual(failure.matched_test_id, self.test_id)
            self.assertIsNotNone(failure.import_batch_id)
        finally:
            db.close()

    def test_missing_record_and_message_still_stored(self):
        db = TestingSession()
        try:
            record_import_failures(db, [{"barcode": "", "status": "unmatched"}], [], self.tech_id)
            db.commit()
            failure = db.query(MachineResultFailure).one()
            self.assertEqual(failure.barcode, "(no barcode)")
            self.assertIn("unmatched", failure.message)
            self.assertIsNone(failure.result_numeric)
        finally:
            db.close()


class TestMachineResultEndpoints(MachineResultTestCase):
    def test_list_open_failures_newest_first_with_details(self):
        self.import_summary()
        r = self.client.get("/machine-results/failures")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["reason"], "unmatched")  # added last
        self.assertEqual(data[0]["imported_by"]["name"], "tech1")
        self.assertIn("No active test order", data[0]["message"])

    def test_filter_by_reason(self):
        self.import_summary()
        data = self.client.get("/machine-results/failures", params={"reason": "duplicate"}).json()
        self.assertEqual([f["reason"] for f in data], ["duplicate"])
        self.assertEqual(self.client.get("/machine-results/failures", params={"reason": "bogus"}).status_code, 422)

    def test_duplicate_includes_link_to_existing_test(self):
        db = TestingSession()
        record_import_failures(db, [{"barcode": "SMP-1", "test_id": self.test_id, "status": "duplicate",
                                     "message": "Already completed."}], [record("SMP-1")], self.tech_id)
        db.commit()
        db.close()
        failure = self.client.get("/machine-results/failures").json()[0]
        self.assertEqual(failure["matched_test_id"], self.test_id)
        self.assertEqual(failure["matched_patient_id"], self.patient_id)
        self.assertEqual(failure["matched_test_name"], "Complete Blood Count (CBC)")

    def test_counts(self):
        ids = self.import_summary()
        self.client.post(f"/machine-results/failures/{ids[0]}/resolve", json={})
        r = self.client.get("/machine-results/failures/counts")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"open": 1, "open_unmatched": 1, "open_duplicate": 0, "resolved": 1})

    def test_resolve_moves_to_resolved_and_logs(self):
        ids = self.import_summary()
        r = self.client.post(f"/machine-results/failures/{ids[1]}/resolve", json={"note": "  Relabeled tube  "})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIsNotNone(body["resolved_at"])
        self.assertEqual(body["resolved_by"]["id"], self.tech_id)
        self.assertEqual(body["resolution_note"], "Relabeled tube")

        open_ids = [f["id"] for f in self.client.get("/machine-results/failures").json()]
        resolved_ids = [f["id"] for f in self.client.get("/machine-results/failures",
                                                         params={"status": "resolved"}).json()]
        self.assertNotIn(ids[1], open_ids)
        self.assertEqual(resolved_ids, [ids[1]])
        self.assertEqual(len(self.client.get("/machine-results/failures", params={"status": "all"}).json()), 2)

        db = TestingSession()
        try:
            log = db.query(ActivityLog).filter(ActivityLog.action == "machine_result_resolved").one()
            self.assertEqual(log.resource_id, str(ids[1]))
        finally:
            db.close()

    def test_resolve_without_body_or_note(self):
        ids = self.import_summary()
        r = self.client.post(f"/machine-results/failures/{ids[0]}/resolve")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["resolution_note"])

    def test_resolve_twice_conflicts(self):
        ids = self.import_summary()
        self.client.post(f"/machine-results/failures/{ids[0]}/resolve", json={})
        self.assertEqual(self.client.post(f"/machine-results/failures/{ids[0]}/resolve", json={}).status_code, 409)

    def test_resolve_missing(self):
        self.assertEqual(self.client.post("/machine-results/failures/999/resolve", json={}).status_code, 404)

    def test_note_too_long_rejected(self):
        ids = self.import_summary()
        r = self.client.post(f"/machine-results/failures/{ids[0]}/resolve", json={"note": "x" * 501})
        self.assertEqual(r.status_code, 422)

    def test_non_lab_staff_forbidden(self):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=self.tech_id, role="patient")
        self.assertEqual(self.client.get("/machine-results/failures").status_code, 403)
        self.assertEqual(self.client.get("/machine-results/failures/counts").status_code, 403)


class TestHL7ImportRecordsFailures(MachineResultTestCase):
    """POST /tests/hl7/import stores what it could not apply."""

    HL7 = "\n".join([
        "BARCODE|SMP-1|Complete Blood Count (CBC)|7.2|x10^3/uL",
        "BARCODE|SMP-1|Complete Blood Count (CBC)|7.4|x10^3/uL",
        "BARCODE|BC-NOPE-404|Complete Blood Count (CBC)|5.1|x10^3/uL",
    ])

    def test_import_stores_unmatched_and_duplicate_records(self):
        r = self.client.post("/tests/hl7/import", json={"raw_content": self.HL7})
        self.assertEqual(r.status_code, 200, r.text)
        summary = r.json()
        self.assertEqual(
            (summary["merged_count"], summary["duplicate_count"], summary["unmatched_count"]), (1, 1, 1)
        )
        self.assertIsNotNone(summary["import_batch_id"])

        failures = {f["reason"]: f for f in self.client.get("/machine-results/failures").json()}
        self.assertEqual(set(failures), {"unmatched", "duplicate"})
        self.assertEqual(failures["unmatched"]["barcode"], "BC-NOPE-404")
        self.assertEqual(failures["unmatched"]["raw_line"], "BARCODE|BC-NOPE-404|Complete Blood Count (CBC)|5.1|x10^3/uL")
        self.assertEqual(failures["duplicate"]["result_numeric"], 7.4)
        self.assertEqual({f["import_batch_id"] for f in failures.values()}, {summary["import_batch_id"]})

        # The matched record was still applied to the test
        test = self.client.get(f"/tests/{self.test_id}").json()
        self.assertEqual(test["result_numeric"], 7.2)

    def test_clean_import_stores_nothing(self):
        r = self.client.post("/tests/hl7/import", json={"raw_content": self.HL7.splitlines()[0]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["import_batch_id"])
        self.assertEqual(self.client.get("/machine-results/failures/counts").json()["open"], 0)


if __name__ == "__main__":
    unittest.main()
