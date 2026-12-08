"""End-to-end browser regression suite for the CLMS frontend (Playwright, Chromium).

For every demo role: signs in through the real login form, checks the landing
page, opens every page that role can reach, and records uncaught page errors,
console errors, failed (5xx) API calls and refused (401/403) API calls. Pages
the role's navbar links to must not be refused. Patients and providers must be
redirected away from staff pages. A few key workflows are driven by hand:
registering a patient, test intake, checkout with a drawn signature, the
patient portal, the provider dashboard and the lockout message.

Needs the stack running (frontend on :5173, API on :8000) on a throwaway
database, and:  pip install playwright httpx && python -m playwright install chromium

    python e2e/ui_regression.py [--json results.json] [--screenshots DIR] [--headed]
"""
import argparse
import json
import re
import sys
import uuid
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

UI = "http://localhost:5173"
API = "http://localhost:8000"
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
HOME = {"patient": "/portal", "physician": "/provider"}
RUN = uuid.uuid4().hex[:6]
SIGNATURE = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


class UISuite:
    def __init__(self, shots: Path, headed: bool):
        self.shots = shots
        self.headed = headed
        self.results: list[dict] = []
        self.api = httpx.Client(base_url=API, timeout=30)

    def check(self, req, desc, ok, detail=""):
        self.results.append({"req": req, "desc": desc, "status": "PASS" if ok else "FAIL",
                             "detail": "" if ok else str(detail)[:500]})
        return ok

    # ---- data setup through the API --------------------------------------
    def token(self, role):
        return self.api.post("/auth/login", json=dict(zip(("email", "password"), DEMO[role]))).json()["access_token"]

    def setup_data(self):
        h = {"Authorization": f"Bearer {self.token('lab_manager')}"}
        for item in ("CBC Reagent Pack", "EDTA Tube", "Lipid Reagent Kit", "Serum Tube",
                     "Urine Test Strip", "Urine Cup"):
            self.api.post("/inventory/receive", headers=h, json={
                "item_name": item, "quantity": 20, "lot_number": f"UI-{RUN}-{item[:8]}",
                "expiration_date": "2030-01-01"})
        p = self.api.post("/patients", headers=h, json={
            "first_name": "UiSeed", "last_name": f"Patient{RUN}", "date_of_birth": "1980-01-01",
            "insurance_provider": "Acme", "policy_number": "P-1"}).json()
        doc = self.api.get("/tests/physicians", headers=h).json()[0]["id"]
        t = self.api.post("/tests", headers=h, json={
            "report_id": f"UI-R-{RUN}", "patient_id": p["id"], "physician_id": doc, "sample_type": "blood",
            "sample_id": f"UI-S-{RUN}", "collection_datetime": "2026-12-01T10:00:00Z", "test_name": "CBC"}).json()
        hc = {"Authorization": f"Bearer {self.token('cashier')}"}
        pur = self.api.post("/purchases", headers=hc, json={
            "patient_id": p["id"], "payment_method": "cash", "items": [{"description": "CBC", "amount": 40}],
            "signature_confirmed": True, "signature_name": "UI Seed", "signature_image": SIGNATURE}).json()
        hp = {"Authorization": f"Bearer {self.token('patient')}"}
        portal = self.api.get("/portal/results", headers=hp).json()
        hd = {"Authorization": f"Bearer {self.token('physician')}"}
        prov = self.api.get("/provider/tests", headers=hd).json()
        self.ids = {"patient": p["id"], "test": t["id"], "purchase": pur["id"],
                    "portal_test": portal[0]["id"], "provider_test": prov[0]["id"]}

    # ---- browser helpers ---------------------------------------------------
    def open_session(self, browser):
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        events = {"pageerror": [], "console": [], "bad": [], "refused": []}

        page.on("pageerror", lambda e: events["pageerror"].append(str(e)))
        page.on("console", lambda m: m.type == "error" and events["console"].append(m.text))

        def on_response(r):
            if not r.url.startswith(API):
                return
            path = r.url[len(API):]
            if r.status >= 500:
                events["bad"].append(f"{r.request.method} {path} -> {r.status}")
            elif r.status in (401, 403):
                events["refused"].append(f"{r.request.method} {path} -> {r.status}")
        page.on("response", on_response)
        return ctx, page, events

    def login(self, page, email, password):
        page.goto(f"{UI}/login")
        page.fill("#email", email)
        page.fill("#password", password)
        page.click("button[type=submit]")

    def visit(self, page, events, path):
        for k in events:
            events[k].clear()
        page.goto(f"{UI}{path}")
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        page.wait_for_timeout(300)
        # Managers and technicians get an alerts dialog (low stock, expiring
        # supplies, critical results) once per session; close it like a user would.
        alerts = page.locator("[aria-labelledby=alerts-modal-title]")
        if alerts.count() and alerts.first.is_visible():
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)

    def shot(self, page, name):
        page.screenshot(path=str(self.shots / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', name)}.png"), full_page=True)

    # ---- per-role sweep ---------------------------------------------------
    def staff_pages(self):
        i = self.ids
        return ["/patients", f"/patients/{i['patient']}", f"/patients/{i['patient']}/edit",
                f"/patients/{i['patient']}/tests", f"/patients/{i['patient']}/tests/{i['test']}",
                "/tests/intake", "/inventory", "/equipment/maintenance", "/machine-results",
                "/unmatched-results", "/reports", "/activity-logs", "/checkout", "/lab-info", "/accounts/new",
                f"/purchases/{i['purchase']}/receipt", "/unlock-accounts", "/change-password"]

    def sweep_role(self, browser, role):
        ctx, page, events = self.open_session(browser)
        email, pw = DEMO[role]
        self.login(page, email, pw)
        expected_home = HOME.get(role, "/patients")
        try:
            page.wait_for_url(f"**{expected_home}*", timeout=8000)
        except Exception:
            pass
        landed = page.url.replace(UI, "")
        self.check("6.2.2/UI", f"{role} signs in through the login form and lands on {expected_home}",
                   landed.startswith(expected_home), f"landed on {landed}")
        self.shot(page, f"{role}_home")

        nav_links = set()
        if role not in HOME:
            nav_links = {a for a in page.eval_on_selector_all(
                "nav a[href]", "els => els.map(e => e.getAttribute('href'))") if a and a.startswith("/")}

        pages = (self.staff_pages() if role not in HOME else
                 ([HOME[role], f"/portal/results/{self.ids['portal_test']}"] if role == "patient" else
                  [HOME[role], f"/provider/tests/{self.ids['provider_test']}"]))
        for path in pages:
            self.visit(page, events, path)
            self.shot(page, f"{role}{path}")
            body = page.inner_text("body").strip()
            self.check("6.1.2/UI", f"{role}: {path} renders without a crash",
                       not events["pageerror"] and len(body) > 40,
                       f"page errors {events['pageerror']}; body length {len(body)}")
            self.check("6.1.2/UI", f"{role}: {path} has no server errors", not events["bad"], events["bad"])
            linked = any(path == l or path.startswith(l.rstrip("/") + "/") for l in nav_links if l != "/")
            if linked:
                self.check("MVP2-a/UI", f"{role}: navbar links to {path} and every call it makes is allowed",
                           not events["refused"], events["refused"])
            elif events["refused"]:
                shown = any(w in body.lower() for w in ("permission", "not allowed", "forbidden",
                                                        "not authorized", "access", "only"))
                self.check("MVP2-a/UI", f"{role}: {path} (not in navbar) explains the refusal instead of failing",
                           shown, f"refused calls {events['refused']} with no explanation on the page")

        if role in HOME:
            for path in ("/patients", "/inventory", "/reports", "/checkout"):
                self.visit(page, events, path)
                now = page.url.replace(UI, "")
                self.check("MVP2-a/UI", f"{role} opening {path} is redirected to their own page",
                           now.startswith(HOME[role]), f"stayed on {now}")
        ctx.close()

    # ---- workflows --------------------------------------------------------
    def flow_register_patient(self, browser):
        ctx, page, events = self.open_session(browser)
        self.login(page, *DEMO["specimen_collector"])
        page.wait_for_url("**/patients*")
        page.get_by_text("Register patient").first.click()
        last = f"Uiflow{RUN}"
        page.fill("#patient-first-name", "Grace")
        page.fill("#patient-last-name", last)
        page.fill("#patient-dob", "1990-02-03")
        page.fill("#patient-phone", "520-555-0111")
        page.fill("#patient-email", f"grace{RUN}@example.com")
        page.fill("#patient-address", "2 Lab Rd")
        has_insurance = page.locator("#patient-insurance-provider, #insurance_provider").count() > 0
        self.check("6.1.4/UI", "patient registration form collects insurance information", has_insurance,
                   "Register New Patient form has no insurance provider / policy number fields")
        page.get_by_role("button", name="Submit Registration").click()
        page.wait_for_timeout(1500)
        self.shot(page, "flow_register_patient")
        self.check("6.1.4/UI", "registering a patient from the Patients page adds them to the list",
                   last in page.inner_text("body"), "new patient not shown after registering")
        ctx.close()

    def flow_test_intake(self, browser):
        ctx, page, events = self.open_session(browser)
        self.login(page, *DEMO["technician"])
        page.wait_for_url("**/patients*")
        presets = ("Complete Blood Count (CBC)", "Lipid Panel", "Comprehensive Metabolic Panel (CMP)",
                   "Hemoglobin A1c", "Urinalysis Complete", "Thyroid Stimulating Hormone (TSH)",
                   "Tissue Biopsy Pathological Exam")
        for preset in presets:
            self.visit(page, events, f"/patients/{self.ids['patient']}/intake")
            page.get_by_text(preset, exact=True).first.click()
            page.select_option("#physician_id", index=1)
            if page.locator("#insurance_provider").input_value() == "":
                page.fill("#insurance_provider", "Acme")
                page.fill("#insurance_policy_number", "P-1")
            page.click("#submit-test-intake-btn")
            page.wait_for_timeout(2000)
            self.shot(page, f"flow_intake_{preset}")
            body = page.inner_text("body")
            ok = "Created Successfully" in body
            err = body[body.find("Error"):][:160] if "Error" in body else "no success message"
            self.check("6.3.1/UI", f"Test Intake form submits the '{preset}' preset", ok and not events["bad"], err)
        ctx.close()

    def flow_checkout(self, browser):
        ctx, page, events = self.open_session(browser)
        self.login(page, *DEMO["cashier"])
        page.wait_for_url("**/patients*")
        self.visit(page, events, f"/checkout?patient={self.ids['patient']}")
        page.wait_for_timeout(800)
        page.get_by_text("+ Add Item").first.click()
        page.locator("input[placeholder='Service description']").last.fill(f"UI checkout {RUN}")
        page.locator("input[placeholder='0.00']").last.fill("25")
        page.locator("label", has_text=re.compile("credit", re.I)).first.click()
        canvas = page.locator("canvas").first
        box = canvas.bounding_box()
        page.mouse.move(box["x"] + 20, box["y"] + 30)
        page.mouse.down()
        for dx in range(20, 220, 20):
            page.mouse.move(box["x"] + dx, box["y"] + 30 + (dx % 40))
        page.mouse.up()
        page.fill("#pos-signature-name", "Ui Customer")
        page.locator("input[type=checkbox]").last.check()
        page.locator("form button[type=submit]").last.click()
        try:
            page.wait_for_url("**/purchases/*/receipt", timeout=8000)
        except Exception:
            pass
        self.shot(page, "flow_checkout")
        self.check("6.6.1-6.6.4/UI", "checkout with credit card and a drawn signature produces a receipt",
                   "/receipt" in page.url and "receipt" in page.inner_text("body").lower(),
                   f"ended on {page.url}")
        ctx.close()

    def flow_portals(self, browser):
        ctx, page, events = self.open_session(browser)
        self.login(page, *DEMO["patient"])
        page.wait_for_url("**/portal*")
        page.wait_for_timeout(1500)
        self.shot(page, "flow_patient_portal")
        self.check("MVP2-a/UI", "patient portal lists the patient's own results",
                   page.locator("table tbody tr, .portal-result, [class*=result]").count() > 0, "no results shown")
        ctx.close()
        ctx, page, events = self.open_session(browser)
        self.login(page, *DEMO["physician"])
        page.wait_for_url("**/provider*")
        page.wait_for_timeout(1500)
        self.shot(page, "flow_provider")
        self.check("MVP2-a/UI", "provider dashboard lists their patients' tests",
                   page.locator("table tbody tr").count() > 0, "no tests shown")
        ctx.close()

    def flow_lockout_and_signup(self, browser):
        h = {"Authorization": f"Bearer {self.token('lab_manager')}"}
        email = f"ui-lock-{RUN}@example.com"
        self.api.post("/auth/register", headers=h, json={"email": email, "password": "Lockui-pass1", "role": "cashier"})
        ctx, page, events = self.open_session(browser)
        for _ in range(5):
            self.login(page, email, "wrong-password")
            page.wait_for_timeout(500)
        self.shot(page, "flow_lockout")
        body = page.inner_text("body").lower()
        self.check("6.2.6/UI", "login page tells the user the account is locked after 5 failed attempts",
                   "locked" in body, body[:200])
        page.goto(f"{UI}/login")
        has_signup = page.locator("a[href='/signup']").count() > 0
        self.check("6.2.1/UI", "login page does not offer public self-signup (accounts come from the lab manager)",
                   not has_signup, "'Create one' link to /signup is shown")
        ctx.close()

    def staff_session(self, browser, role):
        ctx, page, events = self.open_session(browser)
        self.login(page, *DEMO[role])
        page.wait_for_url("**/patients*")
        return ctx, page, events

    def flow_lab_info(self, browser):
        ctx, page, events = self.staff_session(browser, "lab_manager")
        self.visit(page, events, "/lab-info")
        phone = f"520-555-{RUN[:4]}"
        page.fill("#lab-phone", phone)
        page.click("#save-lab-info-btn")
        page.wait_for_timeout(1000)
        self.shot(page, "flow_lab_info_manager")
        self.check("6.1.1/UI", "lab manager edits and saves the lab information",
                   "saved" in page.inner_text("body").lower(), page.inner_text("body")[:200])
        ctx.close()
        ctx, page, events = self.staff_session(browser, "technician")
        self.visit(page, events, "/lab-info")
        self.check("6.1.1/UI", "other staff see the lab information read-only",
                   page.locator("#lab-info-form").count() == 0 and phone in page.inner_text("body"),
                   "form shown or phone missing")
        ctx.close()

    def flow_first_login(self, browser):
        # The lab manager creates the account on the Create Account page (6.2.1)...
        email = f"ui-first-{RUN}@example.com"
        ctx, page, events = self.staff_session(browser, "lab_manager")
        self.visit(page, events, "/accounts/new")
        page.fill("#new-email", email)
        page.fill("#new-password", "Temp-pass1")
        page.select_option("#new-role", "technician")
        page.click("#create-account-btn")
        page.wait_for_timeout(1200)
        self.shot(page, "flow_create_account")
        self.check("6.2.1/UI", "lab manager creates an account from the Create Account page",
                   page.locator("#account-created").count() == 1 and email in page.inner_text("#account-created"),
                   page.inner_text("body")[:200])
        ctx.close()
        ctx, page, events = self.staff_session(browser, "technician")
        self.visit(page, events, "/accounts/new")
        self.check("6.2.1/UI", "other staff can't create accounts", page.locator("#create-account-form").count() == 0,
                   "form shown to a technician")
        ctx.close()
        # ...and the new user must create their own password at first sign-in (6.2.3).
        ctx, page, events = self.open_session(browser)
        self.login(page, email, "Temp-pass1")
        page.wait_for_timeout(1500)
        self.check("6.2.3/UI", "first sign-in goes to Create your password",
                   page.url.endswith("/change-password") and "Create your password" in page.inner_text("body"),
                   page.url)
        self.visit(page, events, "/patients")
        self.check("6.2.3/UI", "other pages send the user back until the password is changed",
                   page.url.endswith("/change-password"), page.url)
        page.fill("#current", "Temp-pass1")
        page.fill("#next", "Own-pass-123")
        page.fill("#confirm", "Own-pass-123")
        page.click("button[type=submit]")
        page.wait_for_timeout(2000)
        self.shot(page, "flow_first_login_done")
        self.check("6.2.3/UI", "after creating a password the user reaches their home page",
                   "/patients" in page.url, page.url)
        ctx.close()

    def flow_supply_order(self, browser):
        item = f"UI Order Kit {RUN}"
        ctx, page, events = self.staff_session(browser, "lab_manager")
        self.visit(page, events, "/inventory")
        page.click("#supply-orders-tab")
        page.fill("#order-item", item)
        page.fill("#order-quantity", "12")
        page.fill("#order-supplier", "UI Supplier")
        page.click("#place-order-btn")
        page.wait_for_timeout(1200)
        row = page.locator("#supply-orders-table tr", has_text=item)
        self.check("6.4.3/UI", "lab manager places a supply order", row.count() == 1 and "ordered" in row.inner_text(),
                   page.inner_text("#supply-orders")[:200])
        self.shot(page, "flow_supply_order_placed")
        ctx.close()
        ctx, page, events = self.staff_session(browser, "technician")
        self.visit(page, events, "/inventory")
        page.click("#supply-orders-tab")
        page.wait_for_timeout(800)
        self.check("6.4.3/UI", "technicians can't place orders", page.locator("#supply-order-form").count() == 0,
                   "order form shown to technician")
        page.locator("#supply-orders-table tr", has_text=item).get_by_role("button", name="Receive").click()
        page.fill("#recv-lot", f"UI-LOT-{RUN}")
        page.fill("#recv-expiry", "2030-01-01")
        page.click("#confirm-receive-btn")
        page.wait_for_timeout(1200)
        self.shot(page, "flow_supply_order_received")
        row = page.locator("#supply-orders-table tr", has_text=item)
        self.check("6.4.4/UI", "a technician books the delivery into stock",
                   "received" in row.inner_text(), row.inner_text())
        ctx.close()

    def flow_record_usage(self, browser):
        ctx, page, events = self.staff_session(browser, "lab_manager")
        self.visit(page, events, "/inventory")
        page.fill("input[placeholder^='Search by item name']", f"UI-LOT-{RUN}")
        page.wait_for_timeout(800)
        row = page.locator("tr", has_text=f"UI-LOT-{RUN}").first
        before = row.inner_text()
        row.get_by_role("button", name="− Use").click()
        page.fill("#usage-quantity", "2")
        page.fill("#usage-reason", "Calibration")
        page.click("#confirm-usage-btn")
        page.wait_for_timeout(1500)
        after = page.locator("tr", has_text=f"UI-LOT-{RUN}").first.inner_text()
        self.shot(page, "flow_record_usage")
        self.check("6.4.5/UI", "lab manager records usage and stock goes down (12 -> 10)",
                   "12" in before and "10" in after and "12" not in after, f"before: {before!r} after: {after!r}")
        ctx.close()

    def run(self):
        self.setup_data()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=not self.headed)
            for role in DEMO:
                self.sweep_role(browser, role)
            for flow in (self.flow_register_patient, self.flow_test_intake, self.flow_checkout,
                         self.flow_portals, self.flow_lockout_and_signup, self.flow_lab_info,
                         self.flow_first_login, self.flow_supply_order, self.flow_record_usage):
                try:
                    flow(browser)
                except Exception as exc:
                    self.check("UI", f"workflow {flow.__name__} ran", False, repr(exc)[:300])
            browser.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--screenshots", default="e2e-screenshots")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    shots = Path(args.screenshots)
    shots.mkdir(parents=True, exist_ok=True)
    suite = UISuite(shots, args.headed)
    try:
        suite.run()
    finally:
        counts = {s: sum(r["status"] == s for r in suite.results) for s in ("PASS", "FAIL")}
        for r in suite.results:
            if r["status"] != "PASS":
                print(f"[{r['status']}] {r['req']:12} {r['desc']}\n              {r['detail']}")
        print(f"\n{counts['PASS']} passed, {counts['FAIL']} failed ({len(suite.results)} checks, run {RUN})")
        if args.json:
            Path(args.json).write_text(json.dumps({"run": RUN, "counts": counts, "results": suite.results},
                                                  indent=2), encoding="utf-8")
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
