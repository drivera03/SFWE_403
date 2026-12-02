import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-testing-32charsmin")

import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.critical_results import evaluate_critical
from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.patient import Patient
from app.models.tests import Physician, SampleType, Test

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def result(test_name="Complete Blood Count (CBC)", result_numeric=None, result_text=None,
           low=4.5, high=11.0, reference_text="4.5 - 11.0 x10^3/uL"):
    return SimpleNamespace(
        test_name=test_name,
        result_numeric=result_numeric,
        result_text=result_text,
        reference_range_low=low,
        reference_range_high=high,
        reference_range_text=reference_text,
    )


class TestEvaluateCritical(unittest.TestCase):
    # Numeric results against per-test critical limits
    def test_normal_value_is_not_critical(self):
        self.assertFalse(evaluate_critical(result(result_numeric=7.0)).is_critical)

    def test_abnormal_but_not_life_threatening_is_not_critical(self):
        # Outside the 4.5-11.0 reference range but inside the 2.0-30.0 critical limits
        self.assertFalse(evaluate_critical(result(result_numeric=15.0)).is_critical)
        self.assertFalse(evaluate_critical(result(result_numeric=3.0)).is_critical)

    def test_critical_low(self):
        check = evaluate_critical(result(result_numeric=1.5))
        self.assertTrue(check.is_critical)
        self.assertIn("critical low", check.reason)

    def test_critical_high(self):
        check = evaluate_critical(result(result_numeric=45.0))
        self.assertTrue(check.is_critical)
        self.assertIn("critical high", check.reason)

    def test_limit_value_itself_is_critical(self):
        self.assertTrue(evaluate_critical(result(result_numeric=2.0)).is_critical)
        self.assertTrue(evaluate_critical(result(result_numeric=30.0)).is_critical)

    def test_decimal_result_from_database(self):
        self.assertTrue(evaluate_critical(result(result_numeric=Decimal("1.0000"))).is_critical)

    def test_test_name_match_ignores_case_and_spacing(self):
        check = evaluate_critical(result(test_name="  comprehensive   METABOLIC panel ", result_numeric=600))
        self.assertTrue(check.is_critical)
        self.assertIn("Glucose", check.reason)

    def test_test_without_configured_limits_is_never_numerically_critical(self):
        check = evaluate_critical(result(test_name="Lipid Panel", result_numeric=9999, low=0, high=200))
        self.assertFalse(check.is_critical)

    def test_hemoglobin_a1c_does_not_use_hemoglobin_limits(self):
        check = evaluate_critical(result(test_name="Hemoglobin A1c", result_numeric=5.0, low=4.0, high=5.6))
        self.assertFalse(check.is_critical)

    def test_no_result_is_not_critical(self):
        self.assertFalse(evaluate_critical(result()).is_critical)

    # Text results against expected reference text
    def urinalysis(self, text):
        return result(test_name="Urinalysis Complete", result_text=text,
                      low=None, high=None, reference_text="Negative / Clear")

    def test_expected_text_is_not_critical(self):
        self.assertFalse(evaluate_critical(self.urinalysis("Negative")).is_critical)
        self.assertFalse(evaluate_critical(self.urinalysis("clear")).is_critical)
        self.assertFalse(evaluate_critical(self.urinalysis("Negative / Clear")).is_critical)
        self.assertFalse(evaluate_critical(self.urinalysis("  NEGATIVE. ")).is_critical)

    def test_unexpected_text_is_critical(self):
        check = evaluate_critical(self.urinalysis("Positive"))
        self.assertTrue(check.is_critical)
        self.assertIn("Positive", check.reason)

    def test_partial_text_match_is_critical(self):
        check = evaluate_critical(result(test_name="Tissue Biopsy Pathological Exam", result_text="Not benign",
                                         low=None, high=None, reference_text="Benign histology"))
        self.assertTrue(check.is_critical)

    def test_text_on_numeric_test_is_not_compared(self):
        # Numeric tests carry descriptive reference text that is not a list of expected answers
        check = evaluate_critical(result(test_name="Thyroid Stimulating Hormone (TSH)", result_text="positive",
                                         low=0.4, high=4.0, reference_text="0.4 - 4.0 uIU/mL"))
        self.assertFalse(check.is_critical)

    def test_text_without_reference_text_is_not_critical(self):
        check = evaluate_critical(result(test_name="Other", result_text="Positive",
                                         low=None, high=None, reference_text=None))
        self.assertFalse(check.is_critical)


class TestCriticalFlagOnUpdate(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="technician")
        self.client = TestClient(app)

        db = TestingSession()
        patient = Patient(first_name="Ana", last_name="Lopez", date_of_birth=None)
        physician = Physician(name="Dr. Gregory House")
        db.add_all([patient, physician])
        db.flush()
        self.patient_id = patient.id
        self.physician_id = physician.id
        self.cbc_id = self._add_test(db, "RPT-1", "SMP-1", "Complete Blood Count (CBC)", 4.5, 11.0,
                                     "4.5 - 11.0 x10^3/uL")
        self.ua_id = self._add_test(db, "RPT-2", "SMP-2", "Urinalysis Complete", None, None, "Negative / Clear",
                                    sample_type=SampleType.URINE)
        db.commit()
        db.close()

    def _add_test(self, db, report_id, sample_id, name, low, high, reference_text, sample_type=SampleType.BLOOD):
        test = Test(
            report_id=report_id, sample_id=sample_id, patient_id=self.patient_id,
            physician_id=self.physician_id, sample_type=sample_type,
            collection_datetime=datetime(2026, 10, 27, 9, 30, tzinfo=timezone.utc),
            collected_by_id=1, test_name=name, reference_range_low=low,
            reference_range_high=high, reference_range_text=reference_text,
        )
        db.add(test)
        db.flush()
        return test.id

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def critical_log_actions(self, test_id):
        db = TestingSession()
        try:
            rows = (db.query(ActivityLog)
                    .filter(ActivityLog.resource_type == "test", ActivityLog.resource_id == str(test_id),
                            ActivityLog.action.like("critical_result_%"))
                    .order_by(ActivityLog.id).all())
            return [(row.action, json.loads(row.details)) for row in rows]
        finally:
            db.close()

    def test_new_test_is_not_critical(self):
        self.assertFalse(self.client.get(f"/tests/{self.cbc_id}").json()["is_critical"])

    def test_critical_numeric_result_sets_flag_and_logs(self):
        r = self.client.put(f"/tests/{self.cbc_id}", json={"result_numeric": 1.2})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["is_critical"])
        logs = self.critical_log_actions(self.cbc_id)
        self.assertEqual([action for action, _ in logs], ["critical_result_flagged"])
        self.assertIn("critical low", logs[0][1]["reason"])
        self.assertEqual(logs[0][1]["result_numeric"], 1.2)

    def test_normal_result_does_not_set_flag_or_log(self):
        r = self.client.put(f"/tests/{self.cbc_id}", json={"result_numeric": 8.0})
        self.assertFalse(r.json()["is_critical"])
        self.assertEqual(self.critical_log_actions(self.cbc_id), [])

    def test_corrected_result_clears_flag_and_logs(self):
        self.client.put(f"/tests/{self.cbc_id}", json={"result_numeric": 50.0})
        r = self.client.put(f"/tests/{self.cbc_id}", json={"result_numeric": 9.0})
        self.assertFalse(r.json()["is_critical"])
        self.assertEqual([action for action, _ in self.critical_log_actions(self.cbc_id)],
                         ["critical_result_flagged", "critical_result_cleared"])

    def test_unrelated_update_keeps_flag_without_new_log(self):
        self.client.put(f"/tests/{self.cbc_id}", json={"result_numeric": 50.0})
        r = self.client.put(f"/tests/{self.cbc_id}", json={"notes": "Called physician"})
        self.assertTrue(r.json()["is_critical"])
        self.assertEqual(len(self.critical_log_actions(self.cbc_id)), 1)

    def test_unexpected_text_result_sets_flag(self):
        r = self.client.put(f"/tests/{self.ua_id}", json={"result_text": "Positive"})
        self.assertTrue(r.json()["is_critical"])

    def test_expected_text_result_does_not_set_flag(self):
        r = self.client.put(f"/tests/{self.ua_id}", json={"result_text": "Negative"})
        self.assertFalse(r.json()["is_critical"])

    def test_rejected_update_does_not_change_flag(self):
        # Completing without a result is rejected, so nothing is saved
        r = self.client.put(f"/tests/{self.cbc_id}", json={"status": "completed"})
        self.assertEqual(r.status_code, 422)
        self.assertFalse(self.client.get(f"/tests/{self.cbc_id}").json()["is_critical"])


if __name__ == "__main__":
    unittest.main()
