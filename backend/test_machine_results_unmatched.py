import os
os.environ.setdefault("SECRET_KEY", "test-machine-results-secret-key-32chars")

from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.dependencies import get_current_user
from app.models.machine_result_raw import MachineResultRaw
from app.routers.machine_results_staging import router


class UnmatchedMachineResultsTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        MachineResultRaw.__table__.create(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="technician")
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_empty_and_out_of_range_pages(self):
        for offset in (0, 100):
            response = self.client.get(f"/machine-results/unmatched?offset={offset}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"total": 0, "limit": 20, "offset": offset, "items": []})

    def test_pending_only_sorted_and_paginated_without_updates(self):
        for id_, status, day in ((1, "pending", 2), (2, "processed", 1), (3, "failed", 1), (4, "pending", 1), (5, "pending", 1)):
            self.db.add(MachineResultRaw(
                id=id_, source="analyzer", message_id=f"msg-{id_}",
                raw_payload=f"BARCODE|BC-{id_}|95", status=status,
                received_at=datetime(2026, 12, day, tzinfo=timezone.utc),
            ))
        self.db.commit()
        response = self.client.get("/machine-results/unmatched?limit=2")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["total"], 3)
        self.assertEqual([row["id"] for row in body["items"]], [4, 5])
        self.assertEqual(body["items"][0]["raw_payload"], "BARCODE|BC-4|95")
        self.assertEqual(body["items"][0]["message_id"], "msg-4")
        self.assertEqual(body["items"][0]["source"], "analyzer")
        self.assertIsNotNone(body["items"][0]["received_at"])
        self.assertIsNone(body["items"][0]["error_message"])
        next_page = self.client.get("/machine-results/unmatched?limit=2&offset=2").json()
        self.assertEqual([row["id"] for row in next_page["items"]], [1])
        self.assertEqual(next_page["total"], 3)
        self.db.expire_all()
        self.assertEqual(self.db.query(MachineResultRaw).filter_by(status="pending").count(), 3)
        self.assertEqual(self.db.query(MachineResultRaw).count(), 5)

    def test_ingested_upload_is_visible(self):
        response = self.client.post("/machine-results/ingest", files={"file": ("results.txt", "BARCODE|BC-1|95", "text/plain")})
        self.assertEqual(response.status_code, 201)
        body = self.client.get("/machine-results/unmatched").json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["id"], response.json()["id"])

    def test_pagination_validation(self):
        for query in ("limit=0", "limit=101", "offset=-1", "limit=abc"):
            self.assertEqual(self.client.get(f"/machine-results/unmatched?{query}").status_code, 422)

    def test_authentication_and_roles(self):
        self.app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/machine-results/unmatched").status_code, 401)
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="patient")
        self.assertEqual(self.client.get("/machine-results/unmatched").status_code, 403)


if __name__ == "__main__":
    unittest.main()
