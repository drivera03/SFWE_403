"""QA for report endpoints (SXFT5-227) and integration stubs (SXFT5-228).

Each test inserts known transactions, generates the report, and checks the
report's numbers against those transactions.
"""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-report-testing-32chars")

import json
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app import models  # noqa: F401
from app.models.activity_log import ActivityLog
from app.models.inventory import InventoryItem
from app.models.maintenance import MaintenanceLog
from app.models.patient import Patient
from app.models.purchase import Purchase
from app.models.tests import Instrument, Physician, ResultStatus, SampleType, Test

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def utc(year, month, day, hour=12, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def as_user(role):
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, email=f"{role}@clms.local", username=role, role=role
    )


class ReportTestBase(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        as_user("lab_manager")
        self.client = TestClient(app)
        self.db = TestingSession()
        self.patient = Patient(first_name="Miles", last_name="Davis")
        self.db.add(self.patient)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()


class TestFinancialReport(ReportTestBase):
    def add_purchase(self, number, total, method, when, status="completed"):
        self.db.add(Purchase(
            receipt_number=number, patient_id=self.patient.id, cashier_id=1,
            total=Decimal(total), payment_method=method, status=status,
            items_json=json.dumps([{"description": "Lab test", "amount": float(total)}]),
            created_at=when,
        ))

    def setUp(self):
        super().setUp()
        self.add_purchase("RCP-1", "75.00", "credit_card", utc(2026, 12, 1, 0, 0))   # first second of range
        self.add_purchase("RCP-2", "25.50", "cash", utc(2026, 12, 1, 15))
        self.add_purchase("RCP-3", "40.00", "credit_card", utc(2026, 12, 3, 23, 59))  # last minute of range
        self.add_purchase("RCP-4", "60.00", "debit_card", utc(2026, 12, 2), status="refunded")
        self.add_purchase("RCP-5", "999.00", "cash", utc(2026, 11, 30, 23, 59))      # before range
        self.add_purchase("RCP-6", "888.00", "cash", utc(2026, 12, 4, 0, 0))         # after range
        self.db.commit()

    def test_totals_match_transactions(self):
        res = self.client.get("/reports/financial", params={"start": "2026-12-01", "end": "2026-12-03"})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()

        # Work the expected numbers out from the purchases in range
        in_range = (
            self.db.query(Purchase)
            .filter(Purchase.receipt_number.in_(["RCP-1", "RCP-2", "RCP-3", "RCP-4"]))
            .all()
        )
        gross = sum(float(p.total) for p in in_range)
        refunds = sum(float(p.total) for p in in_range if p.status == "refunded")

        self.assertEqual(data["transaction_count"], 4)
        self.assertEqual(data["completed_count"], 3)
        self.assertEqual(data["refunded_count"], 1)
        self.assertAlmostEqual(data["gross_sales"], gross)       # 200.50
        self.assertAlmostEqual(data["refunds"], refunds)         # 60.00
        self.assertAlmostEqual(data["net_revenue"], 140.50)
        self.assertAlmostEqual(data["average_sale"], round(140.50 / 3, 2))

        methods = {row["payment_method"]: row for row in data["by_payment_method"]}
        self.assertEqual(methods["credit_card"], {"payment_method": "credit_card", "count": 2, "total": 115.0})
        self.assertEqual(methods["cash"], {"payment_method": "cash", "count": 1, "total": 25.5})
        self.assertNotIn("debit_card", methods)  # only the refunded sale used debit

        self.assertEqual(
            data["daily"],
            [
                {"date": "2026-12-01", "count": 2, "total": 100.5},
                {"date": "2026-12-03", "count": 1, "total": 40.0},
            ],
        )
        # Daily totals add up to net revenue
        self.assertAlmostEqual(sum(d["total"] for d in data["daily"]), data["net_revenue"])

    def test_empty_range(self):
        res = self.client.get("/reports/financial", params={"start": "2025-01-01", "end": "2025-01-31"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["transaction_count"], 0)
        self.assertEqual(res.json()["net_revenue"], 0.0)

    def test_start_after_end_is_400(self):
        res = self.client.get("/reports/financial", params={"start": "2026-12-05", "end": "2026-12-01"})
        self.assertEqual(res.status_code, 400)

    def test_missing_dates_is_422(self):
        self.assertEqual(self.client.get("/reports/financial").status_code, 422)

    def test_billing_role_allowed_but_technician_blocked(self):
        params = {"start": "2026-12-01", "end": "2026-12-03"}
        as_user("billing")
        self.assertEqual(self.client.get("/reports/financial", params=params).status_code, 200)
        as_user("technician")
        self.assertEqual(self.client.get("/reports/financial", params=params).status_code, 403)


class TestInventoryReport(ReportTestBase):
    def log(self, action, when, **details):
        self.db.add(ActivityLog(
            user_id=1, action=action, resource_type="inventory", resource_id="1",
            details=json.dumps(details), timestamp=when,
        ))

    def setUp(self):
        super().setUp()
        today = date.today()
        self.db.add_all([
            InventoryItem(item_name="EDTA Tube", lot_number="E1", quantity=40, reorder_threshold=10,
                          expiration_date=today + timedelta(days=200)),
            InventoryItem(item_name="CBC Reagent Pack", lot_number="C1", quantity=1, reorder_threshold=10,
                          expiration_date=today + timedelta(days=10)),   # low stock + expiring soon
            InventoryItem(item_name="Serum Tube", lot_number="S1", quantity=5, reorder_threshold=0,
                          expiration_date=today - timedelta(days=1)),    # expired
        ])
        self.log("inventory_received", utc(2026, 12, 1), item_name="EDTA Tube", quantity_received=50)
        self.log("inventory_received", utc(2026, 12, 2), item_name="CBC Reagent Pack", quantity_received=5)
        self.log("inventory_deducted", utc(2026, 12, 2), item_name="EDTA Tube", quantity_deducted=3)
        self.log("inventory_deducted", utc(2026, 12, 2), item_name="EDTA Tube", quantity_deducted=7)
        self.log("inventory_deducted", utc(2026, 12, 3), item_name="CBC Reagent Pack", quantity_deducted=4)
        self.log("inventory_removed", utc(2026, 12, 3), item_name="Serum Tube", quantity=2)
        self.log("inventory_received", utc(2026, 11, 15), item_name="EDTA Tube", quantity_received=500)  # outside
        self.db.add(ActivityLog(user_id=1, action="patient_created", resource_type="patient",
                                details="{}", timestamp=utc(2026, 12, 2)))  # not inventory
        self.db.commit()

    def test_movement_matches_activity_log(self):
        res = self.client.get("/reports/inventory", params={"start": "2026-12-01", "end": "2026-12-03"})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()

        self.assertEqual(data["totals"], {"received": 55, "used": 14, "removed": 2})
        items = {row["item_name"]: row for row in data["items"]}
        self.assertEqual(items["EDTA Tube"], {"item_name": "EDTA Tube", "received": 50, "used": 10, "removed": 0, "on_hand": 40})
        self.assertEqual(items["CBC Reagent Pack"]["received"], 5)
        self.assertEqual(items["CBC Reagent Pack"]["used"], 4)
        self.assertEqual(items["Serum Tube"]["removed"], 2)

        self.assertEqual([i["item_name"] for i in data["low_stock"]], ["CBC Reagent Pack"])
        self.assertEqual([i["item_name"] for i in data["expiring_soon"]], ["CBC Reagent Pack"])
        self.assertEqual([i["item_name"] for i in data["expired"]], ["Serum Tube"])

    def test_low_stock_matches_low_stock_endpoint(self):
        report = self.client.get("/reports/inventory", params={"start": "2026-12-01", "end": "2026-12-03"}).json()
        endpoint = self.client.get("/inventory/low-stock").json()
        self.assertEqual(sorted(i["id"] for i in report["low_stock"]), sorted(i["id"] for i in endpoint))

    def test_cashier_blocked(self):
        as_user("cashier")
        res = self.client.get("/reports/inventory", params={"start": "2026-12-01", "end": "2026-12-03"})
        self.assertEqual(res.status_code, 403)


class TestOperationalReport(ReportTestBase):
    def add_test(self, n, name, instrument, collected, received=None, status=ResultStatus.COMPLETED):
        self.db.add(Test(
            report_id=f"R-{n}", sample_id=f"S-{n}", patient_id=self.patient.id,
            physician_id=self.physician.id, sample_type=SampleType.BLOOD,
            collection_datetime=collected, collected_by_id=1,
            instrument_id=instrument.id if instrument else None,
            test_name=name, status=status,
            result_numeric=Decimal("1") if status != ResultStatus.PENDING else None,
            results_received_datetime=received,
        ))

    def setUp(self):
        super().setUp()
        self.physician = Physician(name="Dr. Grey")
        self.analyzer = Instrument(name="Analyzer A")
        self.spare = Instrument(name="Analyzer B")
        self.db.add_all([self.physician, self.analyzer, self.spare])
        self.db.commit()
        # Analyzer A: 2h, 4h and 6h turnarounds, plus one pending test
        self.add_test(1, "CBC", self.analyzer, utc(2026, 12, 1, 8), utc(2026, 12, 1, 10))
        self.add_test(2, "CBC", self.analyzer, utc(2026, 12, 1, 9), utc(2026, 12, 1, 13))
        self.add_test(3, "Lipid Panel", self.analyzer, utc(2026, 12, 2, 8), utc(2026, 12, 2, 14),
                      status=ResultStatus.VALIDATED)
        self.add_test(4, "CBC", self.analyzer, utc(2026, 12, 2, 9), status=ResultStatus.PENDING)
        # No machine: 12h turnaround
        self.add_test(5, "Urinalysis", None, utc(2026, 12, 2, 0), utc(2026, 12, 2, 12))
        # Outside the range
        self.add_test(6, "CBC", self.analyzer, utc(2026, 11, 1, 8), utc(2026, 11, 3, 8))
        self.db.add_all([
            MaintenanceLog(instrument_id=self.analyzer.id, maintenance_type="Calibration",
                           maintenance_date=utc(2026, 12, 1, 7), next_due_date=date.today() + timedelta(days=30)),
            MaintenanceLog(instrument_id=self.spare.id, maintenance_type="Cleaning",
                           maintenance_date=utc(2026, 10, 1), next_due_date=date.today() - timedelta(days=1)),
        ])
        self.db.commit()

    def test_turnaround_matches_tests(self):
        res = self.client.get("/reports/operational", params={"start": "2026-12-01", "end": "2026-12-02"})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()

        self.assertEqual(data["test_count"], 5)
        self.assertEqual(data["status_counts"], {"completed": 3, "pending": 1, "validated": 1})
        # 2, 4, 6, 12 hours
        self.assertEqual(data["turnaround"], {
            "count": 4, "average_hours": 6.0, "median_hours": 5.0, "min_hours": 2.0, "max_hours": 12.0,
        })
        by_test = {row["test_name"]: row for row in data["turnaround_by_test"]}
        self.assertEqual(by_test["CBC"]["average_hours"], 3.0)
        self.assertEqual(by_test["Lipid Panel"]["average_hours"], 6.0)

    def test_machine_performance(self):
        data = self.client.get("/reports/operational", params={"start": "2026-12-01", "end": "2026-12-02"}).json()
        machines = {m["name"]: m for m in data["machines"]}

        a = machines["Analyzer A"]
        self.assertEqual(a["tests_run"], 4)
        self.assertEqual(a["tests_completed"], 3)
        self.assertEqual(a["tests_pending"], 1)
        self.assertEqual(a["completion_rate"], 0.75)
        self.assertEqual(a["turnaround"]["average_hours"], 4.0)
        self.assertEqual(a["maintenance_count"], 1)
        self.assertFalse(a["maintenance_overdue"])

        b = machines["Analyzer B"]
        self.assertEqual(b["tests_run"], 0)
        self.assertIsNone(b["completion_rate"])
        self.assertEqual(b["maintenance_count"], 0)   # its maintenance was in October
        self.assertTrue(b["maintenance_overdue"])

    def test_no_dates_covers_everything(self):
        data = self.client.get("/reports/operational").json()
        self.assertEqual(data["test_count"], 6)
        self.assertEqual(data["turnaround"]["max_hours"], 48.0)

    def test_only_one_date_is_400(self):
        self.assertEqual(self.client.get("/reports/operational", params={"start": "2026-12-01"}).status_code, 400)


class TestIntegrationStubs(ReportTestBase):
    def test_status(self):
        res = self.client.get("/integrations/status")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["ehr"]["enabled"])
        self.assertFalse(res.json()["accounting"]["enabled"])

    def test_stubs_return_501_with_contract_version(self):
        calls = [
            ("get", "/integrations/ehr/patients/1", None),
            ("post", "/integrations/ehr/orders", {"external_order_id": "EHR-1", "patient_id": 1,
                                                  "test_name": "CBC", "physician_name": "Dr. Grey"}),
            ("post", "/integrations/ehr/results", {"test_id": 1}),
            ("post", "/integrations/accounting/transactions", {"start": "2026-12-01", "end": "2026-12-31"}),
        ]
        for method, url, body in calls:
            with self.subTest(url=url):
                res = getattr(self.client, method)(url, json=body) if body else getattr(self.client, method)(url)
                self.assertEqual(res.status_code, 501, res.text)
                self.assertEqual(res.json()["detail"]["status"], "not_implemented")
                self.assertEqual(res.json()["detail"]["contract_version"], "v0")

    def test_bad_body_is_422(self):
        res = self.client.post("/integrations/ehr/results", json={})
        self.assertEqual(res.status_code, 422)

    def test_non_manager_blocked(self):
        as_user("technician")
        self.assertEqual(self.client.get("/integrations/status").status_code, 403)



class TestOperationalReportRoles(ReportTestBase):
    """ConOps 6.5.4: laboratory technicians measure turnaround and machine performance."""

    def test_technicians_and_managers_allowed(self):
        for role in ("technician", "lab_technician", "lab_manager"):
            as_user(role)
            self.assertEqual(self.client.get("/reports/operational").status_code, 200, role)

    def test_other_staff_refused(self):
        for role in ("cashier", "billing", "specimen_collector", "patient"):
            as_user(role)
            self.assertEqual(self.client.get("/reports/operational").status_code, 403, role)


if __name__ == "__main__":
    unittest.main()
