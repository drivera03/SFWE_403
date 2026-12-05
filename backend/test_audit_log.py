"""Exercise audit pagination against the same persisted audit fixtures as the legacy API."""
import unittest

import test_activity_logs as fixtures
from test_activity_logs import app, login_as
from app.dependencies import get_current_user


class TestAuditLog(unittest.TestCase):
    setUp = fixtures.TestActivityLogs.setUp
    tearDown = fixtures.TestActivityLogs.tearDown

    def page(self, **params):
        response = self.client.get("/audit-log", params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_defaults_and_shape(self):
        page = self.page()
        self.assertEqual(set(page), {"total", "limit", "offset", "items"})
        self.assertEqual((page["total"], page["limit"], page["offset"]), (5, 100, 0))
        self.assertEqual([r["id"] for r in page["items"]], [5, 4, 3, 2, 1])
        self.assertIsNone(page["items"][0]["username"])
        self.assertTrue(page["items"][0]["timestamp"].endswith(("Z", "+00:00")))
        self.assertEqual(page["items"][-1]["details"], {"name": "Ana Lopez"})
        self.assertNotIn("password_hash", page["items"][-1])

    def test_pagination_and_total(self):
        first = self.page(limit=2)
        second = self.page(limit=2, offset=2)
        self.assertEqual([r["id"] for r in first["items"]], [5, 4])
        self.assertEqual([r["id"] for r in second["items"]], [3, 2])
        self.assertEqual(second["total"], 5)
        self.assertEqual(second["offset"], 2)
        self.assertEqual(self.page(offset=99)["items"], [])
        self.assertEqual(self.page(offset=99)["total"], 5)

    def test_combined_filters_and_filtered_total(self):
        page = self.page(user_id=2, action="patient_created", resource_type="patient",
                         resource_id="11", start_date="2026-10-02", end_date="2026-10-02")
        self.assertEqual(page["total"], 1)
        self.assertEqual([r["id"] for r in page["items"]], [3])
        page = self.page(action="patient_created", limit=1)
        self.assertEqual(page["total"], 2)
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(self.page(resource_id="missing")["total"], 0)

    def test_search_and_local_day(self):
        self.assertEqual(self.page(search="LIPID")["items"][0]["id"], 2)
        self.assertEqual(self.page(search="%")["total"], 0)
        self.assertEqual(self.page(search="tech@", date="2026-10-01", tz_offset=420)["items"][0]["id"], 2)

    def test_stable_timestamp_ties(self):
        from test_activity_logs import TestingSession
        from app.models.activity_log import ActivityLog
        db = TestingSession()
        db.get(ActivityLog, 4).timestamp = db.get(ActivityLog, 5).timestamp
        db.commit()
        db.close()
        self.assertEqual([r["id"] for r in self.page(limit=2)["items"]], [5, 4])

    def test_access(self):
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/audit-log").status_code, 401)
        for role in ("technician", "patient", "physician", "billing", "specimen_collector"):
            login_as(role)
            self.assertEqual(self.client.get("/audit-log").status_code, 403)
        login_as("manager")
        self.assertEqual(self.client.get("/audit-log").status_code, 200)

    def test_invalid_inputs(self):
        for params in (
            {"limit": 0}, {"limit": 501}, {"offset": -1}, {"user_id": "bad"},
            {"date": "bad"}, {"tz_offset": 841}, {"resource_type": ""},
            {"date": "2026-10-01", "start_date": "2026-10-01"},
            {"start_date": "2026-10-03", "end_date": "2026-10-01"},
            {"end_date": "9999-12-31"},
        ):
            with self.subTest(params=params):
                self.assertEqual(self.client.get("/audit-log", params=params).status_code, 422)


if __name__ == "__main__":
    unittest.main()
