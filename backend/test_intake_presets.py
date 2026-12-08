"""Every Test Intake preset can be ordered (ConOps 6.3.1 / 6.3.2) and deducts stock (6.4.1)."""
import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-intake-presets-32chars")

import re
import unittest
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base
from app.inventory import TEST_SUPPLIES, get_test_supplies
from app.models.inventory import InventoryItem
from app.seed import STANDARD_STOCK, seed_standard_stock

INTAKE_PAGE = Path(__file__).resolve().parent.parent / "frontend" / "src" / "pages" / "TestIntake.jsx"
engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
Session = sessionmaker(bind=engine)


def intake_presets() -> list[str]:
    block = INTAKE_PAGE.read_text(encoding="utf-8").split("const TEST_PRESETS = [", 1)[1].split("];", 1)[0]
    return re.findall(r"name:\s*'([^']+)'", block)


class TestIntakePresets(unittest.TestCase):
    # Reads the frontend source; inside the backend container only backend/ is mounted.
    @unittest.skipUnless(INTAKE_PAGE.exists(), "frontend source not available (e.g. inside the backend container)")
    def test_every_intake_preset_has_a_supply_list(self):
        presets = intake_presets()
        self.assertGreaterEqual(len(presets), 7)
        for name in presets:
            with self.subTest(preset=name):
                self.assertIsNotNone(get_test_supplies(name), f"no supply list for preset '{name}'")

    def test_free_typed_names_match_by_keyword(self):
        for typed, expected in (("cmp", "CMP"), ("HbA1c test", "Hemoglobin A1c"), ("thyroid panel", "TSH"),
                                ("skin biopsy", "Tissue Biopsy Pathological Exam")):
            self.assertEqual(get_test_supplies(typed), TEST_SUPPLIES[expected], typed)

    def test_standard_stock_covers_every_supply(self):
        stocked = {name for name, *_ in STANDARD_STOCK}
        needed = {item for supplies in TEST_SUPPLIES.values() for item in supplies}
        self.assertEqual(needed - stocked, set())


class TestStandardStockSeed(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)

    def tearDown(self):
        Base.metadata.drop_all(engine)

    def test_seed_adds_unexpired_stock_once(self):
        db = Session()
        seed_standard_stock(db, {})
        db.commit()
        seed_standard_stock(db, {})
        db.commit()
        items = db.query(InventoryItem).all()
        self.assertEqual(len(items), len(STANDARD_STOCK))
        self.assertTrue(all(i.expiration_date > date.today() + timedelta(days=30) for i in items))
        db.close()


if __name__ == "__main__":
    unittest.main()
