"""Verify migration round trips and raw message storage without a live database."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.machine_result_raw import MachineResultRaw
from app.migrations import upgrade_database


class MachineResultsRawMigrationTests(unittest.TestCase):
    def test_migration_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            url = f"sqlite:///{directory}/migration.db"
            engine = create_engine(url)
            config = Config(str(Path(__file__).parent / "alembic.ini"))
            with engine.begin() as connection:
                connection.execute(text("CREATE TABLE legacy_sentinel (id INTEGER PRIMARY KEY)"))
                connection.execute(text("INSERT INTO legacy_sentinel VALUES (1)"))
            with patch("app.database.DATABASE_URL", url):
                upgrade_database()
                upgrade_database()
                with Session(engine) as session:
                    payload = "MSH|^~\\&|Analyzer\rOBX|1|NM|GLU||95|mg/dL\r"
                    row = MachineResultRaw(source="analyzer-1", raw_payload=payload)
                    session.add(row)
                    session.commit()
                    session.refresh(row)
                    self.assertEqual(row.raw_payload, payload)
                    self.assertEqual(row.status, "pending")
                    self.assertIsNotNone(row.received_at)
                    self.assertIsNone(row.message_id)
                for values in (
                    {"source": "a", "raw_payload": "x", "status": "invalid"},
                    {"source": "a", "raw_payload": None, "status": "pending"},
                    {"source": None, "raw_payload": "x", "status": "pending"},
                ):
                    with self.assertRaises(IntegrityError), engine.begin() as connection:
                        connection.execute(MachineResultRaw.__table__.insert().values(**values))
                indexes = inspect(engine).get_indexes("machine_results_raw")
                self.assertEqual(indexes[0]["column_names"], ["status", "received_at"])
                command.downgrade(config, "base")
                self.assertNotIn("machine_results_raw", inspect(engine).get_table_names())
                with engine.connect() as connection:
                    self.assertEqual(connection.scalar(text("SELECT id FROM legacy_sentinel")), 1)
                command.upgrade(config, "head")
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
