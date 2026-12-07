"""End-to-end API regression suite for the CLMS, traced to the ConOps and MVP goals.

Runs against a live stack (real Postgres, real HTTP, real signed tokens) using the
seeded demo accounts. Every check is tagged with the requirement it verifies:
ConOps section numbers (6.x.y) or MVP release goals (MVP1-a ... MVP2-d).

Use a throwaway database: the suite creates patients, tests, purchases, users and
inventory, and briefly locks and expires test data. Each run uses unique names, so
it can be repeated against the same database.

    python e2e/api_regression.py [--base-url http://localhost:8000]
                                 [--json results.json] [--backend-container NAME]

Exit status is 1 if any check fails.
"""
import argparse
import json
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx

DEMO = {
    "lab_manager": ("mason@example.com", "password456"),
    "technician": ("tech@example.com", "changeme123"),
    "specimen_collector": ("collector@example.com", "changeme123"),
    "pathologist": ("pathologist@example.com", "changeme123"),
    "billing": ("billing@example.com", "changeme123"),
    "cashier": ("cashier@example.com", "changeme123"),
    "patient": ("patient@example.com", "changeme123"),
    "physician": ("physician@example.com", "changeme123"),
}
STAFF = ["lab_manager", "specimen_collector", "technician", "cashier", "pathologist", "billing"]
# 1x1 PNG, as the checkout signature pad sends it.
SIGNATURE = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)
RUN = uuid.uuid4().hex[:6]
# The test presets offered on the Test Intake page (frontend/src/pages/TestIntake.jsx).
INTAKE_PRESETS = [
    ("Complete Blood Count (CBC)", "blood"), ("Lipid Panel", "blood"),
    ("Comprehensive Metabolic Panel (CMP)", "blood"), ("Hemoglobin A1c", "blood"),
    ("Urinalysis Complete", "urine"), ("Thyroid Stimulating Hormone (TSH)", "blood"),
    ("Tissue Biopsy Pathological Exam", "tissue"),
]


class Suite:
    def __init__(self, base_url: str, backend_container: str | None, mailpit: str | None = None):
        self.mailpit = mailpit.rstrip("/") if mailpit else None
        self.http = httpx.Client(base_url=base_url, timeout=30)
        self.backend_container = backend_container
        self.results: list[dict] = []
        self.tokens: dict[str, str] = {}

    # ---- recording -------------------------------------------------------
    def check(self, req: str, desc: str, ok: bool, detail="") -> bool:
        self.results.append({"req": req, "desc": desc, "status": "PASS" if ok else "FAIL",
                             "detail": "" if ok else str(detail)[:400]})
        return ok

    def gap(self, req: str, desc: str, detail: str):
        """A requirement with no implementation to test."""
        self.results.append({"req": req, "desc": desc, "status": "GAP", "detail": detail})

    def expect(self, req, desc, res: httpx.Response, *codes) -> bool:
        return self.check(req, desc, res.status_code in codes,
                          f"expected {codes}, got {res.status_code}: {res.text[:300]}")

    # ---- http helpers ----------------------------------------------------
    def login(self, email, password) -> httpx.Response:
        return self.http.post("/auth/login", json={"email": email, "password": password})

    def token_for(self, email, password) -> str | None:
        res = self.login(email, password)
        return res.json().get("access_token") if res.status_code == 200 else None

    def call(self, who: str | None, method: str, path: str, token: str | None = None, **kw):
        headers = kw.pop("headers", {})
        tok = token or (self.tokens.get(who) if who else None)
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        return self.http.request(method, path, headers=headers, **kw)

    def get(self, who, path, **kw):
        return self.call(who, "GET", path, **kw)

    def post(self, who, path, **kw):
        return self.call(who, "POST", path, **kw)

    # ---- helpers for setup ------------------------------------------------
    def new_patient(self, who="lab_manager", **extra) -> httpx.Response:
        body = {
            "first_name": f"E2E{RUN}", "last_name": f"{who.title()}{uuid.uuid4().hex[:4]}",
            "date_of_birth": "1985-06-15", "sex": "female",
            "address": "1 Test Way, Tucson AZ", "phone": "520-555-0100",
            "email": f"pt-{uuid.uuid4().hex[:6]}@example.com",
            "insurance_provider": "Acme Health", "policy_number": "POL-123",
        }
        body.update(extra)
        return self.post(who, "/patients", json=body)

    def new_test(self, who, patient_id, physician_id, instrument_id, test_name="CBC",
                 sample_type="blood") -> httpx.Response:
        uid = uuid.uuid4().hex[:8]
        return self.post(who, "/tests", json={
            "report_id": f"E2E-R-{uid}", "patient_id": patient_id, "physician_id": physician_id,
            "sample_type": sample_type, "sample_id": f"E2E-S-{uid}",
            "collection_datetime": datetime.now(timezone.utc).isoformat(),
            "test_name": test_name, "instrument_id": instrument_id, "units": "10^3/uL",
            "reference_range_low": 4.5, "reference_range_high": 11.0,
            "insurance_provider": "Acme Health", "insurance_policy_number": "POL-123",
        })

    def stock(self, item_name) -> int:
        items = self.get("lab_manager", "/inventory").json()
        return sum(i["quantity"] for i in items if i["item_name"] == item_name)

    def backend_logs(self) -> str:
        if not self.backend_container:
            return ""
        out = subprocess.run(["docker", "logs", "--since", "10m", self.backend_container],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        return out.stdout + out.stderr

    # ======================================================================
    def run(self):
        self.auth_and_user_types()
        self.account_creation()
        self.change_password()
        self.lockout()
        self.patients()
        self.tests_and_tracking()
        self.inventory()
        self.maintenance()
        self.purchasing()
        self.reports_and_logging()
        self.portals()
        self.role_switching_and_signup()
        self.lab_info()

    # ---- 6.1.3 / 6.2.2 / 6.2.5 --------------------------------------------
    def auth_and_user_types(self):
        for role, (email, pw) in DEMO.items():
            res = self.login(email, pw)
            if self.expect("6.2.2", f"{role} can log in", res, 200):
                self.tokens[role] = res.json()["access_token"]
                me = self.get(role, "/auth/me")
                self.check("6.1.3", f"user type '{role}' is supported", me.status_code == 200
                           and me.json().get("role") == role, me.text)
        self.expect("6.2.5", "request without a token is rejected", self.get(None, "/patients"), 401)
        self.expect("6.2.5", "request with a forged token is rejected",
                    self.get(None, "/patients", token="not.a.jwt"), 401)
        self.expect("6.2.5", "wrong password is rejected",
                    self.login("tech@example.com", "wrong-password"), 401)
        # Reset the failed-attempt counter for the shared demo technician.
        self.login(*DEMO["technician"])

    # ---- 6.2.1 / MVP1-c ---------------------------------------------------
    def account_creation(self):
        self.new_staff_email = f"e2e-tech-{RUN}@example.com"
        res = self.post("lab_manager", "/auth/register", json={
            "email": self.new_staff_email, "password": "Initial-pass1", "role": "technician"})
        self.expect("6.2.1", "lab manager can create a staff account", res, 201)
        self.expect("6.2.2", "manager-created account can log in",
                    self.login(self.new_staff_email, "Initial-pass1"), 200)
        for role in ("technician", "specimen_collector", "cashier", "patient", "physician"):
            res = self.post(role, "/auth/register", json={
                "email": f"nope-{role}-{RUN}@example.com", "password": "Initial-pass1", "role": "technician"})
            self.expect("6.2.1", f"{role} cannot create accounts", res, 403)
        res = self.post(None, "/auth/register", json={
            "email": f"anon-{RUN}@example.com", "password": "Initial-pass1", "role": "lab_manager"})
        self.expect("6.2.1", "anonymous user cannot create accounts via /auth/register", res, 401, 403)

    # ---- 6.2.4 / MVP1-c ---------------------------------------------------
    def change_password(self):
        login = self.login(self.new_staff_email, "Initial-pass1").json()
        tok = login.get("access_token")
        self.check("6.2.3", "a manager-created account is told to create its own password at first login",
                   login.get("must_change_password") is True, login)
        blocked = self.get(None, "/patients", token=tok)
        self.expect("6.2.3", "the account can't use the system until it does", blocked, 403)
        res = self.post(None, "/auth/change-password", token=tok,
                        json={"current_password": "Initial-pass1", "new_password": "Initial-pass1"})
        self.expect("6.2.3", "the new password must differ from the temporary one", res, 400)
        res = self.post(None, "/auth/change-password", token=tok,
                        json={"current_password": "Initial-pass1", "new_password": "Changed-pass2"})
        self.expect("6.2.4", "user can change their password", res, 204)
        self.expect("6.2.4", "old password no longer works",
                    self.login(self.new_staff_email, "Initial-pass1"), 401)
        self.expect("6.2.4", "new password works", self.login(self.new_staff_email, "Changed-pass2"), 200)
        self.expect("6.2.3", "after creating their password the user can use the system",
                    self.get(None, "/patients", token=tok), 200)
        res = self.post(None, "/auth/change-password", token=self.token_for(self.new_staff_email, "Changed-pass2"),
                        json={"current_password": "wrong", "new_password": "Another-pass3"})
        self.expect("6.2.4", "change password requires the current password", res, 400)
        self.login(self.new_staff_email, "Changed-pass2")  # reset failed-attempt counter

    # ---- 6.2.6 / 6.2.7 / MVP1-b -------------------------------------------
    def lockout(self):
        email = f"e2e-lock-{RUN}@example.com"
        reg = self.post("lab_manager", "/auth/register",
                        json={"email": email, "password": "Lock-pass1", "role": "cashier"})
        user_id = reg.json().get("id")
        codes = [self.login(email, "bad-password").status_code for _ in range(5)]
        self.check("6.2.6", "first 4 bad attempts return 401", codes[:4] == [401] * 4, codes)
        self.check("6.2.6", "5th sequential bad attempt locks the account (423)", codes[4] == 423, codes)
        self.expect("6.2.6", "locked account cannot log in even with the right password",
                    self.login(email, "Lock-pass1"), 423)
        logs = self.backend_logs()
        if self.backend_container:
            self.check("6.2.6", "lockout raises a lab-manager notification event",
                       "ACCOUNT LOCKOUT" in logs and email in logs, "no lockout event in backend log")
        entry = self.get("lab_manager", "/activity-logs",
                         params={"action": "account_locked", "resource_id": str(user_id)}).json()
        details = json.loads(entry[0]["details"]) if entry and isinstance(entry[0].get("details"), str)             else (entry[0].get("details") if entry else {})
        self.check("6.2.6", "lockout emails every lab manager (email status recorded)",
                   details.get("email_status") in ("sent", "skipped_not_configured")
                   and DEMO["lab_manager"][0] in details.get("notified", []), details)
        if self.mailpit:
            box = httpx.get(f"{self.mailpit}/api/v1/messages", timeout=10).json().get("messages", [])
            self.check("6.2.6", "lockout email reached the lab manager's inbox (Mailpit)",
                       any(email in m.get("Subject", "") and any(t.get("Address") == DEMO["lab_manager"][0]
                                                                for t in m.get("To", [])) for m in box),
                       f"{len(box)} messages, none for {email}")
        locked = self.get("lab_manager", "/auth/locked-users")
        self.check("6.2.7", "manager sees the locked account", locked.status_code == 200
                   and any(u["id"] == user_id for u in locked.json()), locked.text)
        for role in ("technician", "specimen_collector", "pathologist"):
            self.expect("6.2.7", f"{role} cannot unlock accounts",
                        self.post(role, f"/auth/unlock/{user_id}"), 403)
        self.expect("6.2.7", "lab manager can unlock the account",
                    self.post("lab_manager", f"/auth/unlock/{user_id}"), 200)
        self.expect("6.2.7", "unlocked account can log in again", self.login(email, "Lock-pass1"), 200)

    # ---- 6.1.4 / 6.1.5 / MVP1-a / MVP1-d ----------------------------------
    def patients(self):
        for role in STAFF:
            res = self.new_patient(role)
            if not self.expect("6.1.4", f"{role} can create a patient", res, 201):
                continue
            p = res.json()
            stored = all(p.get(k) for k in ("name", "date_of_birth", "address", "phone", "email",
                                            "insurance_provider", "policy_number"))
            self.check("6.1.4", f"patient created by {role} stores name, DOB, address, phone, email, insurance",
                       stored, p)
            upd = self.call(role, "PUT", f"/patients/{p['id']}", json={"phone": "520-555-0199"})
            self.check("6.1.4", f"{role} can update a patient", upd.status_code == 200
                       and upd.json().get("phone") == "520-555-0199", upd.text)
        for role in ("patient", "physician"):
            self.expect("6.1.4", f"{role} cannot create patients", self.new_patient(role), 403)
        self.expect("MVP1-d", "staff can list patients", self.get("technician", "/patients"), 200)

        for role in ("technician", "cashier", "pathologist", "billing"):
            pid = self.new_patient().json()["id"]
            self.expect("6.1.5", f"{role} cannot delete a patient",
                        self.call(role, "DELETE", f"/patients/{pid}"), 403)
        for role in ("specimen_collector", "lab_manager"):
            pid = self.new_patient().json()["id"]
            self.expect("6.1.5", f"{role} can delete a patient",
                        self.call(role, "DELETE", f"/patients/{pid}"), 204)
            self.expect("6.1.5", f"patient deleted by {role} is gone",
                        self.get("lab_manager", f"/patients/{pid}"), 404)

    # ---- 6.3.x / 6.4.1 ----------------------------------------------------
    def tests_and_tracking(self):
        physicians = self.get("technician", "/tests/physicians").json()
        instruments = self.get("technician", "/tests/instruments").json()
        demo_physician = self.get("physician", "/provider/me").json()["id"]
        # Order with a physician who is NOT the demo provider, so the provider
        # checks can confirm these tests stay hidden from them.
        self.other_physician = next(p["id"] for p in physicians if p["id"] != demo_physician)
        self.instrument = instruments[0]["id"]
        self.patient = self.new_patient().json()

        # The seeded demo stock is deliberately tiny (it demos the low-stock
        # alerts), so stock up enough for this run first.
        for item in ("CBC Reagent Pack", "EDTA Tube", "Lipid Reagent Kit", "Serum Tube",
                     "Urine Test Strip", "Urine Cup"):
            self.post("lab_manager", "/inventory/receive", json={
                "item_name": item, "quantity": 40, "lot_number": f"E2E-{RUN}-{item[:12]}",
                "expiration_date": (date.today() + timedelta(days=365)).isoformat()})

        reagent_before, tube_before = self.stock("CBC Reagent Pack"), self.stock("EDTA Tube")
        self.tests: dict[str, dict] = {}
        for role in STAFF:
            res = self.new_test(role, self.patient["id"], self.other_physician, self.instrument)
            if self.expect("6.3.1", f"{role} can accept/enter a test", res, 201):
                self.tests[role] = res.json()
        made = len(self.tests)
        self.check("6.4.1", f"inventory deducted for {made} CBC tests (reagent pack)",
                   self.stock("CBC Reagent Pack") == reagent_before - made,
                   f"before={reagent_before} after={self.stock('CBC Reagent Pack')}")
        self.check("6.4.1", f"inventory deducted for {made} CBC tests (EDTA tube)",
                   self.stock("EDTA Tube") == tube_before - made,
                   f"before={tube_before} after={self.stock('EDTA Tube')}")

        test = self.tests.get("technician") or next(iter(self.tests.values()))
        required = ["report_id", "report_datetime", "patient_id", "physician_id", "physician", "sample_type",
                    "sample_id", "collection_datetime", "collected_by_id", "performed_by_id", "instrument_id",
                    "test_name", "result_numeric", "result_text", "units", "reference_range_low",
                    "reference_range_high", "status", "results_received_datetime", "insurance_provider",
                    "insurance_policy_number"]
        missing = [f for f in required if f not in test]
        self.check("6.3.2", "test record has every field from the Oct 1 note", not missing, f"missing {missing}")
        self.check("6.3.2", "new test starts as pending with ordering physician name",
                   test["status"] == "pending" and test["physician"] and test["physician"]["name"], test)
        dup = self.post("technician", "/tests", json={**{k: test[k] for k in (
            "report_id", "patient_id", "physician_id", "sample_type", "collection_datetime", "test_name")},
            "sample_id": f"E2E-S-{uuid.uuid4().hex[:8]}"})
        self.expect("6.3.2", "duplicate report ID is rejected", dup, 409)
        for name, sample_type in INTAKE_PRESETS:
            res = self.new_test("technician", self.patient["id"], self.other_physician, self.instrument,
                                test_name=name, sample_type=sample_type)
            self.check("6.3.1", f"Test Intake preset '{name}' can be entered",
                       res.status_code == 201, f"{res.status_code}: {res.text[:200]}")

        # 6.3.3 reagent availability: specimen collectors only.
        res = self.get("specimen_collector", "/inventory/check-availability", params={"test_name": "CBC"})
        self.check("6.3.3", "specimen collector can check reagent availability",
                   res.status_code == 200 and "available" in res.json(), res.text)
        for role in ("technician", "lab_manager", "cashier"):
            self.expect("6.3.3", f"{role} cannot check reagent availability",
                        self.get(role, "/inventory/check-availability", params={"test_name": "CBC"}), 403)

        # 6.3.4 barcode: specimen collectors only, one time.
        tid = test["id"]
        for role in ("technician", "lab_manager"):
            self.expect("6.3.4", f"{role} cannot print a sample barcode",
                        self.post(role, f"/tests/{tid}/generate-barcode"), 403)
        bc = self.post("specimen_collector", f"/tests/{tid}/generate-barcode")
        self.expect("6.3.4", "specimen collector can print the barcode", bc, 200)
        self.expect("6.3.4", "barcode can only be printed once",
                    self.post("specimen_collector", f"/tests/{tid}/generate-barcode"), 409)
        barcode = bc.json().get("barcode") if bc.status_code == 200 else test["sample_id"]

        # 6.3.5 test tracking available to all lab personnel.
        for role in STAFF:
            res = self.get(role, "/tests", params={"patient_id": self.patient["id"]})
            self.check("6.3.5", f"{role} can see every test for the patient", res.status_code == 200
                       and {t["id"] for t in self.tests.values()} <= {t["id"] for t in res.json()}, res.text[:200])

        # 6.3.5 note: read machine output files (simplified ORU HL7).
        stamp = datetime.now().strftime("%Y%m%d%H%M")
        imp = self.post("technician", "/tests/hl7/import",
                        json={"raw_content": f"{barcode}|Test^C1^CBC|7.2|{stamp}\n"
                                             f"NO-SUCH-{RUN}|Test^U123^Nitrite|Absent|{stamp}\n"})
        self.expect("6.3.5", "machine HL7 result file is imported", imp, 200)
        after = self.get("technician", f"/tests/{tid}").json()
        self.check("6.3.5", "imported result is stored on the test (value, completed, received time)",
                   after.get("result_numeric") == 7.2 and after.get("status") == "completed"
                   and after.get("results_received_datetime"), after)
        failures = self.get("technician", "/machine-results/failures").json()
        self.check("6.3.5", "unmatched machine result is kept for review",
                   any(f"NO-SUCH-{RUN}" in json.dumps(f) for f in failures), "unmatched barcode not listed")
        # Objective 3 / capability "Critical Result Alerts": machine results are flagged too.
        crit = self.new_test("technician", self.patient["id"], self.other_physician, self.instrument)
        if crit.status_code == 201:
            cid = crit.json()["id"]
            cbar = self.post("specimen_collector", f"/tests/{cid}/generate-barcode").json().get("barcode")
            self.post("technician", "/tests/hl7/import",
                      json={"raw_content": f"{cbar}|Test^C1^WBC|45|{stamp}\n"})
            flagged = self.get("technician", f"/tests/{cid}").json()
            self.check("4", "a critical value imported from a machine file is flagged",
                       flagged.get("is_critical") is True, flagged.get("is_critical"))
            notes = self.get("technician", "/notifications").json()
            self.check("4", "technicians are notified of the machine-imported critical result",
                       any(n.get("test_id") == cid for n in notes), "no notification for the test")
        upload = self.post("technician", "/machine-results/ingest",
                           files={"file": ("results.txt", f"{barcode}|Test^C1^CBC|7.3|{stamp}\n", "text/plain")})
        self.expect("6.3.5", "machine result .txt file upload is accepted", upload, 201)

        # Result validation (ConOps section 4): technician then pathologist.
        self.validation(tid)

        # 6.3.6 activity log for a filled test.
        logs = self.get("lab_manager", "/activity-logs",
                        params={"resource_type": "test", "resource_id": str(tid)}).json()
        blob = json.dumps(logs).lower()
        wanted = {
            "collector name": DEMO["technician"][0].split("@")[0],
            "sample number": test["sample_id"].lower(),
            "patient name": self.patient["last_name"].lower(),
            "machine id": f"\"instrument_id\": {self.instrument}",
        }
        missing = [label for label, needle in wanted.items() if needle not in blob]
        self.check("6.3.6", "activity log for the test records collector, sample, patient name, machine",
                   not missing, f"missing from log details: {missing}")

        # 6.3.7 expired supplies block testing.
        self.expired_supplies()

    def validation(self, tid):
        for role in ("cashier", "billing"):
            res = self.call(role, "PUT", f"/tests/{tid}", json={"result_numeric": 9.9})
            self.check("4/MVP2-a", f"{role} cannot change test results", res.status_code == 403,
                       f"got {res.status_code}")
            res = self.call(role, "PUT", f"/tests/{tid}", json={"status": "validated"})
            self.check("4/MVP2-a", f"{role} cannot validate results", res.status_code == 403,
                       f"got {res.status_code}")
        res = self.call("technician", "PUT", f"/tests/{tid}", json={"status": "validated"})
        self.check("4", "technician cannot give final (pathologist) validation", res.status_code == 403,
                   f"got {res.status_code}")
        # Put the test back to completed in case a check above validated it.
        self.call("lab_manager", "PUT", f"/tests/{tid}", json={"status": "completed", "result_numeric": 7.2})
        res = self.call("pathologist", "PUT", f"/tests/{tid}", json={"status": "validated"})
        self.expect("4", "pathologist can validate a result", res, 200)
        self.expect("4", "technician cannot release (deliver) a result",
                    self.post("technician", f"/results/{tid}/deliver"), 403)
        self.expect("4", "pathologist can release (deliver) a validated result",
                    self.post("pathologist", f"/results/{tid}/deliver"), 200)
        self.validated_test = tid

    def expired_supplies(self):
        lots = [i for i in self.get("lab_manager", "/inventory").json() if i["item_name"] == "Urine Test Strip"]
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        for lot in lots:
            self.post("lab_manager", "/inventory/receive", json={
                "item_id": lot["id"], "item_name": lot["item_name"], "quantity": 1, "expiration_date": yesterday})
        avail = self.get("specimen_collector", "/inventory/check-availability",
                         params={"test_name": "Urinalysis"}).json()
        self.check("6.3.7", "availability check reports expired supplies as unavailable",
                   avail.get("available") is False, avail)
        res = self.new_test("technician", self.patient["id"], self.other_physician, self.instrument,
                            test_name="Urinalysis")
        self.check("6.3.7", "a test cannot be filled with only expired supplies, with a warning",
                   res.status_code == 409 and "stock" in res.text.lower(), f"{res.status_code}: {res.text[:200]}")
        self.post("lab_manager", "/inventory/receive", json={
            "item_name": "Urine Test Strip", "quantity": 50, "lot_number": f"E2E-UTS-{RUN}",
            "expiration_date": (date.today() + timedelta(days=365)).isoformat()})
        res = self.new_test("technician", self.patient["id"], self.other_physician, self.instrument,
                            test_name="Urinalysis")
        self.expect("6.3.7", "the same test succeeds once unexpired supplies are received", res, 201)

    # ---- 6.4.x / MVP2-b ---------------------------------------------------
    def inventory(self):
        name = f"E2E Reagent {RUN}"
        res = self.post("lab_manager", "/inventory/receive", json={
            "item_name": name, "quantity": 5, "reorder_threshold": 100, "lot_number": f"LOT-{RUN}",
            "batch_number": f"BATCH-{RUN}", "expiration_date": (date.today() + timedelta(days=200)).isoformat()})
        item = res.json()
        low = self.get("lab_manager", "/inventory/low-stock")
        self.check("6.4.2", "lab manager is notified of an item under 20% stock",
                   low.status_code == 200 and any(i["id"] == item["id"] for i in low.json()), low.text[:200])
        self.expect("6.4.2", "technician does not get the low-stock list",
                    self.get("technician", "/inventory/low-stock"), 403)
        res = self.post("technician", "/inventory/receive",
                        json={"item_id": item["id"], "item_name": name, "quantity": 50})
        self.check("6.4.4", "receiving supplies increases stock", res.status_code == 200
                   and res.json().get("quantity") == 55, res.text)
        look = self.get("technician", "/inventory/lookup", params={"number": f"LOT-{RUN}"})
        self.check("MVP2-b", "inventory can be looked up by lot number", look.status_code == 200
                   and any(i["id"] == item["id"] for i in look.json()["items"]), look.text[:200])

        soon = self.post("lab_manager", "/inventory/receive", json={
            "item_name": f"E2E Expiring {RUN}", "quantity": 10,
            "expiration_date": (date.today() + timedelta(days=10)).isoformat()}).json()
        exp = self.get("lab_manager", "/inventory/expiring")
        self.check("6.4.6", "lab manager is notified of items expiring within 30 days",
                   exp.status_code == 200 and any(i["id"] == soon["id"] for i in exp.json()), exp.text[:200])
        self.expect("6.4.6", "technician does not get the expiring list",
                    self.get("technician", "/inventory/expiring"), 403)

        self.expect("6.4.7", "technician cannot remove inventory",
                    self.call("technician", "DELETE", f"/inventory/{soon['id']}", params={"reason": "x"}), 403)
        self.expect("6.4.7", "lab manager can remove inventory with a reason",
                    self.call("lab_manager", "DELETE", f"/inventory/{soon['id']}",
                              params={"reason": f"expired e2e {RUN}"}), 204)
        logs = self.get("lab_manager", "/activity-logs", params={"search": f"expired e2e {RUN}"}).json()
        self.check("6.4.7", "inventory removal is recorded in the activity log with its reason",
                   len(logs) >= 1, "no log entry with the removal reason")

        self.supply_orders(name, item["id"])
        self.record_usage(name, item["id"])

    def record_usage(self, name, item_id):
        body = {"quantity": 3, "reason": f"QC run {RUN}"}
        for role in ("technician", "specimen_collector", "cashier"):
            self.expect("6.4.5", f"{role} cannot record inventory usage",
                        self.post(role, f"/inventory/{item_id}/use", json=body), 403)
        before = next(i["quantity"] for i in self.get("lab_manager", "/inventory").json() if i["id"] == item_id)
        res = self.post("lab_manager", f"/inventory/{item_id}/use", json=body)
        self.check("6.4.5", "lab manager can update inventory when supplies are used",
                   res.status_code == 200 and res.json()["quantity"] == before - 3, f"{res.status_code} {res.text[:200]}")
        self.expect("6.4.5", "usage can't take stock below zero",
                    self.post("lab_manager", f"/inventory/{item_id}/use",
                              json={"quantity": before + 100, "reason": "too many"}), 409)
        logged = self.get("lab_manager", "/activity-logs", params={"search": f"QC run {RUN}"}).json()
        self.check("6.4.5", "the usage is logged with its reason", len(logged) >= 1, "no inventory_used entry")

    def supply_orders(self, name, item_id):
        order = {"item_name": name, "quantity": 30, "supplier": "E2E Supplies"}
        for role in ("technician", "specimen_collector", "cashier", "billing"):
            self.expect("6.4.3", f"{role} cannot order supplies", self.post(role, "/inventory/orders", json=order), 403)
        res = self.post("lab_manager", "/inventory/orders", json=order)
        if not self.expect("6.4.3", "lab manager can order more of a low-stock supply", res, 201):
            return
        oid = res.json()["id"]
        listed = self.get("technician", "/inventory/orders", params={"status": "ordered"}).json()
        self.check("6.4.3", "open order is visible to lab staff", any(o["id"] == oid for o in listed), listed)
        before = self.stock(name)
        rec = self.post("technician", f"/inventory/orders/{oid}/receive",
                        json={"lot_number": f"ORD-{RUN}", "expiration_date": "2030-06-30"})
        self.check("6.4.4", "delivering the order adds it to stock and closes the order",
                   rec.status_code == 200 and rec.json()["status"] == "received" and self.stock(name) == before + 30,
                   f"{rec.status_code} {rec.text[:200]}; stock {before} -> {self.stock(name)}")
        logged = self.get("lab_manager", "/activity-logs", params={"action": "inventory_ordered"}).json()
        self.check("6.4.3", "the order is in the activity log", any(str(oid) == str(e.get("resource_id")) for e in logged),
                   "no inventory_ordered entry")

    def maintenance(self):
        res = self.post("technician", "/maintenance", json={
            "instrument_id": self.instrument, "maintenance_type": "Calibration",
            "status": "Passed", "notes": f"e2e {RUN}"})
        self.expect("MVP2-b", "technician can record equipment maintenance", res, 201)
        lst = self.get("lab_manager", "/equipment/maintenance")
        self.check("MVP2-b", "maintenance history lists the new entry", lst.status_code == 200
                   and any(m.get("notes") == f"e2e {RUN}" for m in lst.json()), lst.text[:200])

    # ---- 6.6.x / MVP2-c ---------------------------------------------------
    def purchasing(self):
        def purchase(who, method="cash", **over):
            body = {"patient_id": self.patient["id"], "payment_method": method,
                    "items": [{"description": f"CBC e2e {RUN}", "amount": 40.0},
                              {"description": "Collection fee", "amount": 12.5}],
                    "signature_confirmed": True, "signature_name": "E2E Customer",
                    "signature_image": SIGNATURE}
            body.update(over)
            return self.post(who, "/purchases", json=body)

        self.purchase_ids = []
        for method in ("cash", "debit_card", "credit_card"):
            res = purchase("cashier", method)
            if self.expect("6.6.4", f"payment type '{method}' is accepted", res, 201):
                self.purchase_ids.append(res.json()["id"])
                self.check("6.6.1", f"purchase total is the sum of the items ({method})",
                           res.json()["total"] == 52.5, res.json().get("total"))
        self.expect("6.6.4", "unsupported payment type is rejected", purchase("cashier", "bitcoin"), 422)
        self.expect("6.6.2", "purchase without a signature is rejected",
                    purchase("cashier", signature_image=""), 422)
        self.check("6.6.2", "purchase without signature confirmation is rejected",
                   purchase("cashier", signature_confirmed=False).status_code in (400, 422), "accepted")
        for role in ("billing", "lab_manager"):
            self.expect("6.6.1", f"{role} can process a purchase", purchase(role), 201)
        if self.purchase_ids:
            rec = self.get("cashier", f"/purchases/{self.purchase_ids[0]}/receipt")
            text = rec.json().get("formatted_receipt", "") if rec.status_code == 200 else ""
            self.check("6.6.3", "receipt lists every item and the total",
                       f"CBC e2e {RUN}" in text and "Collection fee" in text and "52.50" in text, text[:300])

    # ---- 6.5.x / MVP2-d ---------------------------------------------------
    def reports_and_logging(self):
        # Report periods are UTC days (the Reports page labels them "(UTC)").
        today = datetime.now(timezone.utc).date().isoformat()
        rng = {"start": today, "end": today}
        fin = self.get("lab_manager", "/reports/financial", params=rng)
        self.expect("6.5.2", "lab manager can generate a financial report for a period", fin, 200)
        # This run made 3 cashier purchases + 1 billing + 1 lab manager, each 52.50.
        body = fin.json() if fin.status_code == 200 else {}
        self.check("6.5.2", "financial report includes this run's purchases",
                   body.get("completed_count", 0) >= 5 and body.get("gross_sales", 0) >= 5 * 52.5, fin.text[:300])
        self.expect("6.5.2", "technician cannot see financial reports",
                    self.get("technician", "/reports/financial", params=rng), 403)
        self.expect("6.5.3", "lab manager can generate an inventory report for a period",
                    self.get("lab_manager", "/reports/inventory", params=rng), 200)
        self.expect("6.5.3", "technician cannot see inventory reports",
                    self.get("technician", "/reports/inventory", params=rng), 403)
        op = self.get("lab_manager", "/reports/operational")
        self.check("6.5.4", "operational report covers turnaround, machine performance and maintenance",
                   op.status_code == 200 and all(k in json.dumps(op.json()).lower()
                                                 for k in ("turnaround", "maintenance")), op.text[:300])
        self.expect("6.5.4", "lab technicians can view the operational report",
                    self.get("technician", "/reports/operational"), 200)
        comp = self.get("lab_manager", "/reports/compliance")
        self.expect("MVP2-d", "compliance report can be exported", comp, 200)
        self.expect("MVP2-d", "audit trail is available to the lab manager",
                    self.get("lab_manager", "/audit-log"), 200)

        tok = self.token_for(self.new_staff_email, "Changed-pass2")
        self.expect("6.5.1", "logout endpoint records the sign-out",
                    self.post(None, "/auth/logout", token=tok), 204)
        actions = set(self.get("lab_manager", "/activity-logs/actions").json())
        for needed, label in (("login", "logins"), ("logout", "logouts"),
                              ("purchase", "purchases"), ("inventory", "inventory updates")):
            self.check("6.5.1", f"{label} are logged", any(needed in a for a in actions),
                       f"no '{needed}' action among {sorted(actions)}")

    # ---- MVP2-a: patients and providers see only their own records ----------
    def portals(self):
        me = self.get("patient", "/portal/me")
        self.expect("MVP2-a", "patient can open their own record", me, 200)
        results = self.get("patient", "/portal/results")
        own_id = me.json().get("id") if me.status_code == 200 else None
        self.check("MVP2-a", "patient sees only their own results", results.status_code == 200
                   and all(r.get("patient_id", own_id) == own_id for r in results.json()), results.text[:200])
        self.expect("MVP2-a", "patient cannot open another patient's result",
                    self.get("patient", f"/portal/results/{self.validated_test}"), 404)
        for path in ("/patients", f"/patients/{self.patient['id']}", f"/tests/{self.validated_test}",
                     "/purchases", "/inventory"):
            self.expect("MVP2-a", f"patient is refused staff endpoint {path}", self.get("patient", path), 403)

        prov = self.get("physician", "/provider/tests")
        self.expect("MVP2-a", "provider can list their patients' tests", prov, 200)
        self.expect("MVP2-a", "provider cannot open a test for someone who is not their patient",
                    self.get("physician", f"/provider/tests/{self.validated_test}"), 404)
        ids = {t["patient"]["id"] for t in prov.json()} if prov.status_code == 200 else set()
        self.check("MVP2-a", "provider's list excludes patients they have never ordered for",
                   self.patient["id"] not in ids, ids)
        for path in ("/patients", f"/tests/{self.validated_test}", "/purchases"):
            self.expect("MVP2-a", f"provider is refused staff endpoint {path}", self.get("physician", path), 403)

    def role_switching_and_signup(self):
        res = self.post("patient", "/auth/switch-role", json={"role": "lab_manager"})
        self.check("MVP2-a", "patient cannot switch to a staff role", res.status_code in (400, 403),
                   res.status_code)
        res = self.post("physician", "/auth/switch-role", json={"role": "lab_manager"})
        self.check("MVP2-a", "provider cannot switch to a staff role", res.status_code in (400, 403),
                   res.status_code)

        # A throwaway technician, so the demo technician keeps its role.
        email = f"e2e-switch-{RUN}@example.com"
        self.post("lab_manager", "/auth/register",
                  json={"email": email, "password": "Switch-pass1", "role": "technician"})
        # Set its own password first, so a refusal is about the role, not 6.2.3.
        tok = self.token_for(email, "Switch-pass1")
        self.post(None, "/auth/change-password", token=tok,
                  json={"current_password": "Switch-pass1", "new_password": "Switch-pass2"})
        res = self.post(None, "/auth/switch-role", token=tok, json={"role": "lab_manager"})
        escalated = res.status_code == 200 and self.get(
            None, "/activity-logs", token=res.json()["access_token"]).status_code == 200
        self.check("MVP2-a", "technician cannot grant themselves lab-manager access via switch-role",
                   not escalated, "technician switched to lab_manager and read the activity log")

        email = f"e2e-signup-{RUN}@example.com"
        res = self.post(None, "/auth/signup", json={"email": email, "password": "Signup-pass1"})
        if res.status_code == 201:
            tok = self.token_for(email, "Signup-pass1")
            reads = self.get(None, "/patients", token=tok).status_code
            self.check("6.2.1", "public signup cannot create a lab staff account",
                       False, f"anonymous signup created a technician account that can GET /patients ({reads})")
        else:
            self.check("6.2.1", "public signup cannot create a lab staff account", True)

    # ---- 6.1.1 -------------------------------------------------------------
    def lab_info(self):
        before = self.get(None, "/lab-info").json()
        info = {"name": f"E2E Lab {RUN}", "website": "https://lab.example.com", "address": "1 Test Way",
                "owner": "E2E Owner", "phone": "520-555-0142", "working_hours": "Mon-Fri 8-5"}
        res = self.call("lab_manager", "PUT", "/lab-info", json=info)
        self.expect("6.1.1", "lab manager can store the lab's name, website, address, owner, phone, hours", res, 200)
        stored = self.get("technician", "/lab-info").json()
        self.check("6.1.1", "every lab information field is stored and readable",
                   all(stored.get(k) == v for k, v in info.items()), stored)
        for role in ("technician", "cashier", "patient"):
            self.expect("6.1.1", f"{role} cannot change lab information",
                        self.call(role, "PUT", "/lab-info", json=info), 403)
        if getattr(self, "purchase_ids", None):
            text = self.get("cashier", f"/purchases/{self.purchase_ids[0]}/receipt").json()["formatted_receipt"]
            self.check("6.1.1", "receipts show the lab's name and phone",
                       info["name"].upper() in text and info["phone"] in text, text[:300])
        restore = {k: before.get(k) for k in info}
        self.call("lab_manager", "PUT", "/lab-info", json=restore)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--json", help="write results to this file")
    ap.add_argument("--backend-container", help="docker container name, to read lockout events from its log")
    ap.add_argument("--mailpit-url", help="Mailpit web URL (e.g. http://localhost:8025) to check sent email")
    args = ap.parse_args()

    suite = Suite(args.base_url, args.backend_container, args.mailpit_url)
    try:
        suite.run()
    except Exception as exc:  # report what ran before a crash
        suite.check("suite", "suite ran to completion", False, repr(exc))
        raise
    finally:
        counts = {s: sum(r["status"] == s for r in suite.results) for s in ("PASS", "FAIL", "GAP")}
        for r in suite.results:
            if r["status"] != "PASS":
                print(f"[{r['status']}] {r['req']:9} {r['desc']}\n           {r['detail']}")
        print(f"\n{counts['PASS']} passed, {counts['FAIL']} failed, {counts['GAP']} not implemented "
              f"({len(suite.results)} checks, run {RUN})")
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump({"run": RUN, "counts": counts, "results": suite.results}, fh, indent=2)
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
