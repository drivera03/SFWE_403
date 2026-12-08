"""ConOps 6.4.5: the lab manager can update inventory when supplies are used."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-inventory-usage-32chars")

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
from app.models.inventory import InventoryItem

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestInventoryUsage(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        db = TestingSession()
        item = InventoryItem(item_name="CBC Reagent Pack", lot_number="L1", quantity=10, reorder_threshold=5)
        db.add(item)
        db.commit()
        self.item_id = item.id
        db.close()
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def use(self, role, **body):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=3, role=role)
        return self.client.post(f"/inventory/{self.item_id}/use", json={"quantity": 4, "reason": "QC run", **body})

    def quantity(self):
        db = TestingSession()
        qty = db.get(InventoryItem, self.item_id).quantity
        db.close()
        return qty

    def test_manager_records_usage_and_it_is_logged(self):
        res = self.use("lab_manager")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["quantity"], 6)
        db = TestingSession()
        entry = db.query(ActivityLog).filter(ActivityLog.action == "inventory_used").one()
        details = json.loads(entry.details)
        db.close()
        self.assertEqual((details["previous_quantity"], details["quantity"], details["quantity_change"]), (10, 6, -4))
        self.assertEqual(details["reason"], "QC run")

    def test_only_the_lab_manager(self):
        for role in ("technician", "specimen_collector", "cashier", "patient"):
            self.assertEqual(self.use(role).status_code, 403, role)
        self.assertEqual(self.quantity(), 10)

    def test_cannot_use_more_than_in_stock(self):
        self.assertEqual(self.use("lab_manager", quantity=11).status_code, 409)
        self.assertEqual(self.use("lab_manager", quantity=10).json()["quantity"], 0)

    def test_quantity_and_reason_are_required(self):
        self.assertEqual(self.use("lab_manager", quantity=0).status_code, 422)
        self.assertEqual(self.use("lab_manager", reason="").status_code, 422)

    def test_unknown_item(self):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=3, role="lab_manager")
        res = self.client.post("/inventory/999/use", json={"quantity": 1, "reason": "x"})
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
