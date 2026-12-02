import os
os.environ.setdefault("SECRET_KEY", "test-machine-results-secret-key-32chars")

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.dependencies import get_current_user
from app.models.machine_result_raw import MachineResultRaw
from app.routers import machine_results_staging as machine_results


class MachineResultsIngestTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        MachineResultRaw.__table__.create(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.app = FastAPI()
        self.app.include_router(machine_results.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="technician")
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def upload(self, content, **kwargs):
        return self.client.post("/machine-results/ingest", files={"file": ("results.txt", content, "text/plain")}, **kwargs)

    def test_upload_stages_full_batch_and_returns_parsed_records(self):
        content = "BARCODE|BC-1|Glucose|95|mg/dL\r\nBARCODE|BC-2|Culture|Negative|\r\n"
        response = self.upload(content, data={"source": "analyzer-1", "message_id": "msg-1"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["record_count"], 2)
        row = self.db.query(MachineResultRaw).one()
        self.assertEqual(row.raw_payload, content)
        self.assertEqual(row.source, "analyzer-1")
        self.assertEqual(row.message_id, "msg-1")
        self.assertEqual(row.status, "pending")
        self.assertEqual(response.json()["id"], row.id)
        self.assertEqual(response.json()["records"][1]["result_text"], "Negative")

    def test_segment_and_key_value_formats(self):
        for content in ("OBR|1||BC-1|Glucose\rOBX|1|NM|Glucose||95|mg/dL", "BARCODE: BC-1\nRESULT: 95 mg/dL"):
            with self.subTest(content=content):
                self.assertEqual(self.upload(content).status_code, 201)

    def test_invalid_uploads_insert_nothing(self):
        for content in (b"", b"  ", b"unrecognized text", b"\xff", b"BARCODE|BC-1", b"BARCODE|BC-1|Glucose|NaN|mg/dL", b"\x00"):
            with self.subTest(content=content):
                self.assertEqual(self.upload(content).status_code, 422)
        self.assertEqual(self.db.query(MachineResultRaw).count(), 0)

    def test_size_and_form_validation(self):
        with patch.object(machine_results, "MAX_UPLOAD_BYTES", 10):
            self.assertEqual(self.upload(b"x" * 11).status_code, 413)
        self.assertEqual(self.upload("BARCODE|BC-1|95", data={"source": " "}).status_code, 422)
        self.assertEqual(self.client.post("/machine-results/ingest").status_code, 422)
        self.assertEqual(self.db.query(MachineResultRaw).count(), 0)

    def test_authentication_and_role(self):
        self.app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.upload("BARCODE|BC-1|95").status_code, 401)
        self.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="patient")
        self.assertEqual(self.upload("BARCODE|BC-1|95").status_code, 403)
        self.assertEqual(self.db.query(MachineResultRaw).count(), 0)

    def test_database_failure_rolls_back(self):
        with patch.object(self.db, "commit", side_effect=SQLAlchemyError("private database detail")):
            response = self.upload("BARCODE|BC-1|95")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("private database detail", response.text)
        self.assertEqual(self.db.query(MachineResultRaw).count(), 0)


if __name__ == "__main__":
    unittest.main()
