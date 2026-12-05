import os
os.environ.setdefault("DATABASE_URL", "sqlite://")

import unittest

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (registers tables)
from app.database import Base
from app.models import User

# Own in-memory engine, so this never touches the application database even when
# another test module imported app.database first.
engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class TestUserModel(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = TestingSession()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)

    def test_defaults(self):
        self.db.add(User(email="tech@example.com", password_hash="fakehash", role="technician"))
        self.db.commit()

        user = self.db.query(User).filter_by(email="tech@example.com").one()
        self.assertIsNotNone(user.id)
        self.assertEqual(user.role, "technician")
        self.assertFalse(user.is_locked)
        self.assertEqual(user.failed_attempts, 0)
        self.assertEqual(user.failed_login_attempts, 0)
        self.assertIsNone(user.locked_until)
        self.assertIsNone(user.patient_id)
        self.assertIsNone(user.physician_id)

    def test_email_is_unique(self):
        self.db.add(User(email="dup@example.com", password_hash="h", role="technician"))
        self.db.commit()
        self.db.add(User(email="dup@example.com", password_hash="h", role="billing"))
        with self.assertRaises(IntegrityError):
            self.db.commit()


if __name__ == "__main__":
    unittest.main()
