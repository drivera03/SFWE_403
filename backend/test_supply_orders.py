"""ConOps 6.4.3: only the lab manager orders new reagents, test kits or consumables.
Deliveries are booked into inventory by any lab staff member (6.4.4)."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-supply-orders-32chars")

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
ORDER = {"item_name": "CBC Reagent Pack", "quantity": 25, "supplier": "Acme Diagnostics"}


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestSupplyOrders(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        Base.metadata.drop_all(engine)
        app.dependency_overrides.clear()

    def as_user(self, role, user_id=1):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id, role=role)

    def order(self):
        self.as_user("lab_manager")
        res = self.client.post("/inventory/orders", json=ORDER)
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    def actions(self):
        db = TestingSession()
        rows = [a.action for a in db.query(ActivityLog).order_by(ActivityLog.id)]
        db.close()
        return rows

    def test_only_the_lab_manager_can_order(self):
        for role in ("technician", "specimen_collector", "cashier", "billing", "pathologist"):
            self.as_user(role)
            self.assertEqual(self.client.post("/inventory/orders", json=ORDER).status_code, 403, role)
        order = self.order()
        self.assertEqual((order["status"], order["quantity"], order["ordered_by_id"]), ("ordered", 25, 1))
        self.assertEqual(self.actions(), ["inventory_ordered"])

    def test_staff_receive_the_delivery_into_stock(self):
        order = self.order()
        self.as_user("technician", user_id=7)
        res = self.client.post(f"/inventory/orders/{order['id']}/receive",
                               json={"lot_number": "LOT-NEW-1", "expiration_date": "2030-01-01"})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["status"], body["received_quantity"], body["received_by_id"]), ("received", 25, 7))
        db = TestingSession()
        lot = db.get(InventoryItem, body["inventory_item_id"])
        self.assertEqual((lot.item_name, lot.quantity, lot.lot_number), ("CBC Reagent Pack", 25, "LOT-NEW-1"))
        db.close()
        self.assertEqual(self.actions(), ["inventory_ordered", "inventory_order_received", "inventory_received"])

    def test_partial_delivery_and_list_filter(self):
        order = self.order()
        self.as_user("technician")
        self.client.post(f"/inventory/orders/{order['id']}/receive", json={"quantity": 10})
        self.order()
        self.as_user("technician")
        open_orders = self.client.get("/inventory/orders", params={"status": "ordered"}).json()
        self.assertEqual(len(open_orders), 1)
        everything = self.client.get("/inventory/orders").json()
        self.assertEqual([o["status"] for o in everything], ["ordered", "received"])  # open first
        self.assertEqual(everything[1]["received_quantity"], 10)

    def test_cancel_is_manager_only_and_closes_the_order(self):
        order = self.order()
        self.as_user("technician")
        self.assertEqual(self.client.post(f"/inventory/orders/{order['id']}/cancel").status_code, 403)
        self.as_user("lab_manager")
        self.assertEqual(self.client.post(f"/inventory/orders/{order['id']}/cancel").json()["status"], "cancelled")
        self.as_user("technician")
        self.assertEqual(self.client.post(f"/inventory/orders/{order['id']}/receive", json={}).status_code, 409)

    def test_invalid_orders_are_rejected(self):
        self.as_user("lab_manager")
        self.assertEqual(self.client.post("/inventory/orders", json={**ORDER, "quantity": 0}).status_code, 422)
        self.assertEqual(self.client.post("/inventory/orders", json={**ORDER, "item_name": ""}).status_code, 422)
        self.assertEqual(self.client.post("/inventory/orders/999/receive", json={}).status_code, 404)

    def test_patients_and_providers_are_refused(self):
        for role in ("patient", "physician"):
            self.as_user(role)
            self.assertEqual(self.client.get("/inventory/orders").status_code, 403, role)


if __name__ == "__main__":
    unittest.main()
