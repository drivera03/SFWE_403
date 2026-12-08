# SFWE 403 – Clinical Lab Management System

A clinical laboratory management system with a FastAPI + PostgreSQL backend and a
React (Vite) frontend. Laboratory staff manage patients, test orders, machine
results, inventory, equipment maintenance, and billing. Patients and ordering
physicians sign in to their own read-only views of results.

## Contents

- [Build and run (recreating the system)](#build-and-run-recreating-the-system)
- [Docker setup in detail](#docker-setup-in-detail)
- [Demo accounts](#demo-accounts) and [creating accounts](#creating-accounts)
- [Roles and landing pages](#roles-and-landing-pages)
- [Laboratory information](#laboratory-information) · [Supply orders](#supply-orders)
- [Patient results portal](#patient-results-portal) · [Provider view](#provider-ordering-physician-view)
- [Running the tests](#running-the-tests)
- [Database setup and migrations](#database-setup-and-migrations)
- [File guide](#file-guide): what every file contains
- [Feature reference](#feature-reference): JWT, inventory deduction, machine results, reports, audit log, integrations

## Build and run (recreating the system)

CLMS is a web application, so its "executable" is a set of **Docker images**
built from this repository and started together by Docker Compose:

| Container | Built from | What runs in it | Port |
| --------- | ---------- | --------------- | ---- |
| `clms_backend` | `backend/Dockerfile`: Python 3.13 + `backend/requirements.txt` | FastAPI REST API (`backend/app`) | 8000 |
| `clms_frontend` | `frontend/Dockerfile`: Node 20 + `frontend/package.json` | React web app (Vite) | 5173 |
| `clms_db` | `postgres:16` image | PostgreSQL database (data in the `pgdata` volume) | 5432 |
| `clms_mailpit` | `axllent/mailpit` image | Development email inbox (lockout emails) | 8025 |

These steps rebuild and start the whole system from a fresh clone on Windows,
macOS or Linux.

**1. Install the prerequisites:** [Docker Desktop](https://www.docker.com/products/docker-desktop/)
(includes Docker Compose v2) and Git. Start Docker Desktop, then check:

```sh
docker --version
docker compose version
```

**2. Get the source code:**

```sh
git clone https://github.com/drivera03/SFWE_403.git
cd SFWE_403
```

**3. Build the images and start every service:**

```sh
docker compose up -d --build
```

The first build downloads the base images and installs the Python and Node
dependencies (a few minutes). On first start the backend creates the database
tables, applies the Alembic migrations, and seeds demo accounts, patients,
physicians, instruments, inventory and results. Watch it with
`docker compose logs -f backend` until it prints `Application startup complete.`

**4. Check that it works:**

- http://localhost:8000/health returns `{"status":"ok"}`.
- Open http://localhost:5173 and sign in as the lab manager
  `mason@example.com` / `password456` (all accounts: [Demo accounts](#demo-accounts)).

**5. Run the tests (optional):**

```sh
docker compose exec backend python -m unittest discover -p "test_*.py"   # backend unit tests
docker compose exec frontend npm run lint                                  # frontend lint
```

The end-to-end suites are described in [Running the tests](#running-the-tests).

**Production build of the frontend (optional).** The `frontend` container runs
the Vite development server. To produce the static, optimized web app that any
web server can host:

```sh
docker compose exec frontend npm run build    # writes frontend/dist/
```

**Stopping and rebuilding:**

| Task | Command |
| ---- | ------- |
| Stop (data is kept) | `docker compose down` |
| Start again | `docker compose up -d` |
| After pulling changes (always safe) | `docker compose up -d --build` |
| Start over with an empty database | `docker compose down -v && docker compose up -d --build` |

To run without Docker, see [backend/README.md](backend/README.md#running-without-docker)
and [frontend/README.md](frontend/README.md#running).

### Application URLs

| What          | URL                             |
| ------------- | ------------------------------- |
| Frontend      | http://localhost:5173           |
| Backend API   | http://localhost:8000           |
| API docs      | http://localhost:8000/docs      |
| Health check  | http://localhost:8000/health    |
| DB check      | http://localhost:8000/db-check  |
| Email inbox   | http://localhost:8025 (Mailpit) |

### Email

The backend emails every lab manager when an account is locked after 5 failed
sign-ins (ConOps 6.2.6). In Docker, mail goes to **Mailpit**, a local catcher:
open http://localhost:8025 to read it. Nothing reaches real addresses. To send
real mail, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
`SMTP_FROM` and `SMTP_STARTTLS` on the backend (see `backend/.env.example`). With
no `SMTP_HOST`, nothing is sent; either way the lockout entry in the activity
log records who was notified and the email status (`sent`,
`skipped_not_configured` or `failed`).

## Docker setup in detail

`docker-compose.yml` defines four services:

| Service    | Container       | Port | Details |
| ---------- | --------------- | ---- | ------- |
| `db`       | `clms_db`       | 5432 | PostgreSQL 16. Data is kept in the `pgdata` named volume. |
| `backend`  | `clms_backend`  | 8000 | FastAPI on Python 3.13, run with `uvicorn --reload`. `./backend` is mounted into the container. |
| `frontend` | `clms_frontend` | 5173 | Vite dev server on Node 20. `./frontend` is mounted; `node_modules` stays inside the container. |
| `mailpit`  | `clms_mailpit`  | 8025 | Development mail catcher: every email the backend sends appears at http://localhost:8025. |

### Environment variables

The Compose file sets everything the stack needs for local development, so no
`.env` file is required to run with Docker.

| Variable | Service | Default in Compose | Purpose |
| -------- | ------- | ------------------ | ------- |
| `DATABASE_URL` | backend | `postgresql+psycopg2://clms_user:yourpassword@db:5432/clms_db` | Database connection |
| `SECRET_KEY` | backend | `your-secret-key-here` | JWT signing secret (placeholder – local only) |
| `ALGORITHM` | backend | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | backend | `30` | Token lifetime |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS`, `SMTP_FROM` | backend | `mailpit`, `1025`, `false`, `CLMS <no-reply@clms.local>` | Outgoing email (see [Email](#email)); `SMTP_USERNAME`/`SMTP_PASSWORD` for a real server |
| `VITE_API_BASE_URL` | frontend | `http://127.0.0.1:8000` | Backend URL used by the browser |
| `CHOKIDAR_USEPOLLING` | frontend | `true` | Makes hot reload work with mounted volumes |

`backend/.env.example` and `frontend/.env.example` show the same settings for
running outside Docker: copy them to `backend/.env` (or `frontend/.env`). See the
[backend README](backend/README.md#running-without-docker) for details.

The database password and `SECRET_KEY` in `docker-compose.yml` are placeholders
for local development only. Never reuse them on a shared or deployed server.

### Common Docker commands

| Task | Command |
| ---- | ------- |
| Start everything | `docker compose up -d` |
| Stop everything | `docker compose down` |
| Rebuild after dependency changes | `docker compose up -d --build` |
| Rebuild one service | `docker compose up -d --build backend` |
| View logs (all / follow one service) | `docker compose logs` / `docker compose logs -f backend` |
| Check running containers | `docker compose ps` |
| Restart the backend (re-runs startup seeding) | `docker compose restart backend` |
| Open a shell in the backend | `docker compose exec backend bash` |
| Open a Postgres prompt | `docker compose exec db psql -U clms_user -d clms_db` |
| **Reset the database (deletes all data)** | `docker compose down -v && docker compose up -d --build` |

### When to rebuild

Code changes in `backend/` and `frontend/` reload automatically. Rebuild only
when dependencies change (`backend/requirements.txt` or `frontend/package.json`):

```sh
docker compose up -d --build
```

If the frontend reports a missing package after pulling, its `node_modules`
volume is stale. Rebuild and renew it:

```sh
docker compose up -d --build --renew-anon-volumes frontend
```

### Troubleshooting

- **Port already in use (5432, 8000, 5173 or 8025):** stop the other process (often a
  local Postgres or another dev server), or change the host port in
  `docker-compose.yml`, e.g. `"5433:5432"`.
- **Sign-in shows "Cannot reach the server" / network error:** the backend is
  not running. Run `docker compose logs backend`. An error such as
  `cannot import name 'command' from 'alembic'` means the image is older than
  `backend/requirements.txt`; rebuild it with `docker compose up -d --build`.
- **Backend keeps restarting:** run `docker compose logs backend`. A failed
  migration stops startup on purpose. If your local data is disposable, reset
  the database with `docker compose down -v`.
- **New demo accounts are missing after pulling:** restart the backend
  (`docker compose restart backend`). Seeding runs on every startup and only adds
  what is missing.
- **Login works in the API docs but not the browser:** confirm the frontend is
  using `VITE_API_BASE_URL=http://127.0.0.1:8000` and the backend is up at
  http://localhost:8000/health.

## Demo accounts

These accounts are created automatically on backend startup
(`backend/app/seed.py`). They are **temporary and for local development only**.

| Role | Email | Password | Lands on |
| ---- | ----- | -------- | -------- |
| Lab manager | `mason@example.com` | `password456` | `/patients` |
| Technician | `tech@example.com` | `changeme123` | `/patients` |
| Specimen collector | `collector@example.com` | `changeme123` | `/patients` |
| Pathologist | `pathologist@example.com` | `changeme123` | `/patients` |
| Billing | `billing@example.com` | `changeme123` | `/patients` |
| Cashier | `cashier@example.com` | `changeme123` | `/patients` |
| Patient | `patient@example.com` | `changeme123` | `/portal` |
| Physician (provider) | `physician@example.com` | `changeme123` | `/provider` |

The demo patient (Ana Lopez) has several results, including a glucose trend, an
out-of-range potassium, a preliminary TSH, and a pending A1c. The demo physician
is linked to the first seeded physician, who ordered Ana's tests and has a second
patient (Marcus Reyes) with a critical potassium and a preliminary result.

### Creating accounts

- **There is no self-signup.** Only the lab manager creates accounts (ConOps
  6.2.1); `POST /auth/signup` returns 403 and `/signup` redirects to sign-in.
- **In the app:** sign in as a lab manager and open **Create Account**
  (`/accounts/new`). Enter the email, a temporary password and the role; for a
  patient or provider account, also pick their patient or physician record.
- **Through the API:** `POST /auth/register` (lab manager token). The `role` is
  required, and passwords must be 8 characters to 72 bytes. Patient and
  physician accounts must be linked to an existing record:

  ```json
  { "email": "pat@example.com", "password": "changeme123", "role": "patient", "patient_id": 3 }
  { "email": "doc@example.com", "password": "changeme123", "role": "physician", "physician_id": 2 }
  ```

  A missing `patient_id`/`physician_id` returns 422; an ID that doesn't exist
  returns 404. An email already in use returns 409.
- **First sign-in (ConOps 6.2.3):** the password the lab manager sets is
  temporary. At first sign-in the user is sent to **Create your password** and
  can't use anything else (the API answers 403 with
  `X-Password-Change-Required: true`) until they choose a new one: 8 characters
  to 72 bytes, different from the temporary password, and not their email or
  username. The seeded demo accounts are exempt.

## Roles and landing pages

Valid roles: `lab_manager`, `technician`, `lab_technician`, `specimen_collector`,
`pathologist`, `billing`, `cashier`, `physician`, `patient`.

After sign-in each user goes to their home page (`frontend/src/utils/roleHome.js`):

- **Patients** → `/portal`. They can only open the portal pages.
- **Physicians** → `/provider`. They can only open the provider pages.
- **Everyone else (lab staff)** → `/patients`. Staff pages are closed to patients
  and physicians.

Routes are gated in the frontend by `RoleRoute` (`frontend/src/components/RoleRoute.jsx`);
users who open a page they can't use are redirected to their own home. The
backend enforces the same rules on every API request.

The navbar's role switcher (`POST /auth/switch-role`) is a testing aid for **lab
manager accounts only**: a manager can act as another staff role to check what it
sees, then switch back. The account's stored role never changes; the active role
lives only in the token (`GET /auth/me` returns both `role` and `account_role`).
No other account can switch, so nobody can grant themselves more access, and no
account can switch *into* the patient or physician role, since those must be
linked to a record by a lab manager.

## Laboratory information

The lab's name, website, address, owner, phone number and working hours (ConOps
6.1.1) are stored once and printed on receipts. Lab managers edit them on
**Lab Info** (`/lab-info`); other staff can view that page read-only. A
placeholder is seeded on first start.

| Endpoint | Who | Does |
| -------- | --- | ---- |
| `GET /lab-info` | anyone | Current lab information |
| `PUT /lab-info` | lab manager | Replace it (`name` required); changes are logged as `lab_info_updated` |

## Supply orders

Only the lab manager orders new reagents, test kits or consumables (ConOps
6.4.3), on **Inventory → Supply Orders**. Low-stock items without an open order
are offered as one-click reorders. When a delivery arrives, any lab staff
member books it in with **Receive** (quantity, lot, expiration), which adds the
stock and closes the order.

| Endpoint | Who | Does |
| -------- | --- | ---- |
| `POST /inventory/orders` | lab manager | Order `item_name`, `quantity`; optional `supplier`, `expected_date`, `notes` (logged `inventory_ordered`) |
| `GET /inventory/orders?status=` | lab staff | Orders, open first (`ordered`, `received`, `cancelled`) |
| `POST /inventory/orders/{id}/receive` | lab staff | Book the delivery into stock (quantity defaults to the amount ordered) |
| `POST /inventory/orders/{id}/cancel` | lab manager | Cancel an open order |

**Recording usage (ConOps 6.4.5).** Test intake deducts supplies automatically.
For supplies used any other way (calibration, QC runs, spillage), a lab manager
uses **− Use** on the item's row, or `POST /inventory/{id}/use` with `quantity`
and `reason`. Stock can't go below zero; each use is logged as `inventory_used`
with the reason and the before/after quantities.

## Patient results portal

Sign in as `patient@example.com` to see `/portal`: a list of the patient's own
results, with trend charts for repeated tests, and a detail page per result at
`/portal/results/:testId`.

API (role `patient`; the account must have a linked `patient_id`):

| Endpoint | Returns |
| -------- | ------- |
| `GET /portal/me` | The linked patient's name and date of birth |
| `GET /portal/results` | All of the patient's tests, newest first |
| `GET /portal/results/{test_id}` | One test; another patient's test returns 404 |

Only **validated** results are released to patients. Pending and completed (not
yet validated) tests are listed, but their values, flags, and critical status
are hidden (`released: false`). Released results include a `flag` of `low`,
`normal`, or `high` computed from the reference range.

## Provider (ordering physician) view

Sign in as `physician@example.com` to see `/provider`: a summary of the
physician's patients' tests, a patient list (patients with critical results first),
and a detail page per test at `/provider/tests/:testId`.

API (role `physician`; the account must have a linked `physician_id`):

| Endpoint | Returns |
| -------- | ------- |
| `GET /provider/me` | Physician profile with final/preliminary/pending counts across all their patients' tests |
| `GET /provider/patients` | Patients with at least one test this physician ordered, with pending/abnormal/critical counts over all of each patient's tests |
| `GET /provider/tests?patient_id=` | Every test for this physician's patients, including tests other physicians ordered (`ordered_by_me: false`), newest first, optionally for one patient |
| `GET /provider/tests/{test_id}` | One test; a test for someone who is not this physician's patient returns 404 |

Each test has a `report_status`: `final` (validated), `preliminary` (completed,
not yet validated), or `pending` (no result). Unlike the patient portal,
physicians see preliminary values. Pending tests hide values and flags.

## Running the tests

Backend tests use `unittest` with an in-memory SQLite database, so they don't
touch your Postgres data. Run them inside the backend container:

```sh
# Everything
docker compose exec backend python -m unittest discover -p "test_*.py"

# One or more modules
docker compose exec backend python -m unittest test_portal test_provider -v
```

Or from `backend/` in a local Python environment with `requirements.txt`
installed: `python -m unittest discover -p "test_*.py"`.

Frontend linting:

```sh
docker compose exec frontend npm run lint
```

### End-to-end regression suites

`e2e/` holds two suites that run against the **live stack** (real Postgres, real
HTTP, the seeded demo accounts). Every check is tagged with the ConOps section
(6.x.y) or MVP goal it verifies.

- `e2e/api_regression.py`: every role and workflow through the API (accounts,
  lockout, patients, test intake, barcodes, machine results, validation,
  inventory, purchases, reports, logging, patient/provider scoping).
- `e2e/ui_regression.py`: signs in through the browser as every role, opens every
  page that role can reach, and drives the key workflows (register a patient,
  test intake for every preset, checkout with a drawn signature, portals, lockout).

**Run them against a throwaway database**: they create patients, tests,
purchases and users, and briefly lock and expire test data. For example, start
a separate Compose project with its own volume (stop the dev stack first; the
suites use ports 5173 and 8000), then:

```sh
pip install -r e2e/requirements.txt && python -m playwright install chromium
python e2e/api_regression.py --backend-container <backend container name>
python e2e/ui_regression.py --screenshots e2e-screenshots
```

Each prints its failures and a summary, and exits non-zero if anything failed.
Requirements that have no implementation yet are reported as `GAP`.

## Database setup and migrations

On startup the backend:

1. applies pending Alembic migrations (`backend/alembic/versions/`, currently only
   the `machine_results_raw` staging table);
2. creates any missing application tables from the SQLAlchemy models;
3. adds newer columns to existing tables (`ensure_schema_columns` in
   `backend/app/main.py`), e.g. `users.patient_id` and `users.physician_id`;
4. seeds demo data that isn't already present.

So for normal development, pulling and restarting the backend is enough. A few
one-off scripts exist for databases created before certain changes. They are
safe to run more than once unless noted:

```sh
docker compose exec backend python -m app.migrate_tests       # physicians, instruments, tests tables
docker compose exec backend python -m app.migrate_purchases   # purchases table + signature columns
docker compose exec backend python -m app.migrate_merge_lab_tests  # one-time: fold old lab_tests into tests
```

`migrate_tests` creates `physicians`, `instruments`, and `tests` if absent,
including the required `tests.patient_id` foreign key. Existing rows are
preserved. The `patients` and `users` tables must already exist; an incompatible
existing `tests` table causes an explicit error instead of silently leaving the
foreign key missing.

If your local database is in a confusing state and the data is disposable, the
simplest fix is a reset: `docker compose down -v && docker compose up -d --build`.

## File guide

What every file in the repository contains. More detail on the backend and
frontend internals is in [backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md).

### Repository root

| File | Contents |
| ---- | -------- |
| `README.md` | This guide: how to build and run the system, features, and what each file contains |
| `docker-compose.yml` | Defines the four containers (database, backend, frontend, Mailpit), their ports, settings and the `pgdata` volume |
| `.gitignore` | Files git should not track (Python caches, `node_modules`, `.env`, build output, test screenshots) |

### `backend/`: configuration and tooling

| File | Contents |
| ---- | -------- |
| `backend/Dockerfile` | Builds the backend image: Python 3.13, installs `requirements.txt`, runs the API with uvicorn on port 8000 |
| `backend/requirements.txt` | Python dependencies (FastAPI, SQLAlchemy, Alembic, psycopg2, PyJWT, pwdlib/argon2, bcrypt, ...) |
| `backend/.env.example` | Example settings for running the backend outside Docker (database URL, JWT secret, SMTP email) |
| `backend/README.md` | Backend developer guide: running with and without Docker, code layout, startup, auth, API overview, tests |
| `backend/alembic.ini` | Alembic (database migration tool) configuration |
| `backend/alembic/README` | Note on the Alembic environment |
| `backend/alembic/env.py` | Points Alembic at the app's database URL and model metadata |
| `backend/alembic/script.py.mako` | Template for new migration files |
| `backend/alembic/versions/0001_machine_results_raw.py` | Migration that creates the raw machine-result staging table |
| `backend/seed_data.py` | Older standalone seed script (`python seed_data.py`); the app now seeds itself at startup (`app/seed.py`) |
| `backend/samples/machine_results/README.md` | Describes the sample analyzer files |
| `backend/samples/machine_results/hl7_results.txt` | Sample analyzer output in HL7 OBR/OBX segment format |
| `backend/samples/machine_results/barcode_results.txt` | Sample analyzer output in pipe-delimited `BARCODE\|...` format |
| `backend/samples/machine_results/key_value_results.txt` | Sample analyzer output in `BARCODE: / RESULT:` key-value format |
| `backend/samples/machine_results/invalid_results.txt` | Malformed analyzer output, used to test error handling |

### `backend/app/`: application core

| File | Contents |
| ---- | -------- |
| `backend/app/__init__.py` | Marks `app` as a Python package |
| `backend/app/main.py` | Creates the FastAPI app: CORS, startup (migrations, schema columns, seeding), router registration, `/health`, `/db-check` |
| `backend/app/database.py` | Database engine, session factory, `Base` model class, `get_db` dependency |
| `backend/app/security.py` | Password hashing and verification, JWT access-token creation and decoding |
| `backend/app/dependencies.py` | `get_current_user` (token check, first-login password rule), `require_role`, and the role groups used for access control |
| `backend/app/seed.py` | Demo data created on every startup if missing: accounts, physicians, instruments, inventory, standard stock, lab info, demo patient/provider results |
| `backend/app/activity_logger.py` | `log_activity()`: writes activity-log (audit) entries |
| `backend/app/activity_hooks.py` | Activity-log helpers for inventory changes, purchases and test results (incl. the ConOps 6.3.6 specimen fields) |
| `backend/app/inventory.py` | Supplies each test type consumes, and stock deduction at test intake (earliest-expiring lot first, expired lots never used) |
| `backend/app/barcode.py` | Generates and formats specimen barcodes |
| `backend/app/hl7_parser.py` | Parses analyzer result files (ConOps 6.3.5 format, HL7 segments, BARCODE and key-value lines) |
| `backend/app/hl7_matcher.py` | Matches parsed results to tests, stores them, flags critical values and notifies technicians |
| `backend/app/machine_results.py` | Records analyzer results that could not be applied to a test (unmatched or duplicate) |
| `backend/app/critical_results.py` | Critical (panic) value limits per test and the rule for flagging a result |
| `backend/app/critical_notifications.py` | Creates and resolves technician notifications for critical results |
| `backend/app/notifications.py` | Notification events for lockouts, low stock and expiring supplies (written to the server log) |
| `backend/app/mailer.py` | Sends email over SMTP (lockout emails to lab managers); skips sending when SMTP isn't configured |
| `backend/app/migrations.py` | Runs pending Alembic migrations at startup |
| `backend/app/migrate_tests.py` | One-off script: creates the test-intake tables on an older database |
| `backend/app/migrate_merge_lab_tests.py` | One-off script: merges the old `lab_tests` table into `tests` |
| `backend/app/migrate_purchases.py` | One-off script: creates the purchases table and signature columns on an older database |

### `backend/app/models/`: database tables (SQLAlchemy)

| File | Contents |
| ---- | -------- |
| `backend/app/models/__init__.py` | Imports every model so all tables are registered |
| `backend/app/models/user.py` | `User`: login account, role, lockout state, first-login flag, link to a patient or physician record |
| `backend/app/models/patient.py` | `Patient`: name, date of birth, sex, address, phone, email, insurance |
| `backend/app/models/tests.py` | `Test` (the lab test/order with sample, results, status, critical flag, delivery), `Physician`, `Instrument` |
| `backend/app/models/inventory.py` | `InventoryItem`: a lot of a reagent, kit or consumable (quantity, lot/batch, expiry, reorder threshold, machine) |
| `backend/app/models/supply_order.py` | `SupplyOrder`: an order for more supplies (ordered, received or cancelled) |
| `backend/app/models/maintenance.py` | `MaintenanceLog`: calibration and maintenance records per instrument |
| `backend/app/models/purchase.py` | `Purchase`: a point-of-sale transaction with items, payment type and signature |
| `backend/app/models/activity_log.py` | `ActivityLog`: one audit-trail entry (who, what, when, details) |
| `backend/app/models/notification.py` | `Notification`: a critical-result alert for a user |
| `backend/app/models/machine_result.py` | `MachineResultFailure`: an analyzer result that could not be applied |
| `backend/app/models/machine_result_raw.py` | `MachineResultRaw`: an uploaded analyzer file kept for processing |
| `backend/app/models/lab_info.py` | `LabInfo`: the laboratory's name, website, address, owner, phone and hours |

### `backend/app/schemas/`: request and response formats (Pydantic)

| File | Contents |
| ---- | -------- |
| `backend/app/schemas/__init__.py` | Marks `schemas` as a package |
| `backend/app/schemas/auth.py` | Login, registration, password change, token and user formats; valid roles |
| `backend/app/schemas/patient.py` | Patient create/update/response formats |
| `backend/app/schemas/test.py` | Test intake, update and response formats; physician, instrument, barcode and HL7 import formats |
| `backend/app/schemas/inventory.py` | Inventory item, receive, availability, lot lookup, supply order and usage formats |
| `backend/app/schemas/maintenance.py` | Maintenance log formats |
| `backend/app/schemas/purchase.py` | Purchase and receipt formats; payment types and signature validation |
| `backend/app/schemas/activity_log.py` | Activity-log and audit-log formats |
| `backend/app/schemas/notification.py` | Notification format |
| `backend/app/schemas/machine_result.py` | Machine-result failure formats |
| `backend/app/schemas/machine_result_raw.py` | Staged analyzer upload formats |
| `backend/app/schemas/portal.py` | Patient portal formats (only fields safe to show a patient) |
| `backend/app/schemas/patient_result.py` | Patient-facing result formats for `/results/mine` |
| `backend/app/schemas/provider.py` | Provider (physician) view formats |
| `backend/app/schemas/result_delivery.py` | Result-delivery response format |
| `backend/app/schemas/integration.py` | Request formats for the future EHR and accounting integrations |
| `backend/app/schemas/lab_info.py` | Lab information formats |

### `backend/app/routers/`: API endpoints

| File | Endpoints |
| ---- | --------- |
| `backend/app/routers/__init__.py` | Marks `routers` as a package |
| `backend/app/routers/auth.py` | `/auth`: login, logout, register (lab manager), change password, locked users, unlock, current user, role switch (manager testing aid) |
| `backend/app/routers/patients.py` | `/patients`: list, create, view, update, delete patients |
| `backend/app/routers/tests.py` | `/tests`: test intake, list, view, update results/status, delete, barcodes, physicians, instruments, HL7 import |
| `backend/app/routers/inventory.py` | `/inventory`: stock list, low stock, expiring, receive, availability check, lot lookup, record usage, remove, supply orders |
| `backend/app/routers/maintenance.py` | `/maintenance`, `/equipment/maintenance`: equipment maintenance logs |
| `backend/app/routers/purchases.py` | `/purchases`: checkout and receipts |
| `backend/app/routers/reports.py` | `/reports`: financial, inventory, operational and compliance (CSV) reports |
| `backend/app/routers/activity_logs.py` | `/activity-logs`: searchable activity log (lab manager) |
| `backend/app/routers/audit_log.py` | `/audit-log`: paginated audit trail (lab manager) |
| `backend/app/routers/notifications.py` | `/notifications`: the signed-in user's critical-result alerts |
| `backend/app/routers/machine_results.py` | `/machine-results/failures`: review and resolve unmatched analyzer results |
| `backend/app/routers/machine_results_staging.py` | `/machine-results/ingest`, `/machine-results/unmatched`: analyzer file uploads |
| `backend/app/routers/results.py` | `/results`: deliver (release) validated results; a patient's own results |
| `backend/app/routers/portal.py` | `/portal`: patient portal (own record and results only) |
| `backend/app/routers/provider.py` | `/provider`: provider view (their patients' tests only) |
| `backend/app/routers/lab_info.py` | `/lab-info`: read (public) and update (lab manager) laboratory information |
| `backend/app/routers/integrations.py` | `/integrations`: documented stubs for future EHR and accounting integration |

### `backend/`: tests (`python -m unittest discover -p "test_*.py"`)

Each file tests one area against an in-memory SQLite database.

| File | Tests |
| ---- | ----- |
| `backend/test_register.py` | Account registration by the lab manager |
| `backend/test_signup.py` | Public self-signup is refused (only the lab manager creates accounts) |
| `backend/test_first_login_password.py` | Users must create their own password at first sign-in |
| `backend/test_auth_features.py` | Login, tokens, role checks and password change |
| `backend/test_unlock.py` | Account lockout and unlock by the lab manager |
| `backend/test_lockout_email.py` | Lab managers are emailed when an account locks |
| `backend/test_login_logging.py` | Logins, failed logins, lockouts and logouts are logged |
| `backend/test_switch_role.py` | Role switcher is lab-manager only and never changes stored roles |
| `backend/test_user_model.py` | User model and schema upgrade |
| `backend/test_new_features.py` | Registration, role-based access and related account features |
| `backend/test_patients.py` | Patient create, update, delete and permissions |
| `backend/test_test_intake.py` | Test intake, required fields and validation |
| `backend/test_intake_presets.py` | Every Test Intake preset has supplies and can be ordered |
| `backend/test_barcode_and_reagents.py` | One-time barcode printing and the expired-reagent block |
| `backend/test_result_roles.py` | Who may enter and validate results |
| `backend/test_critical_results.py` | Critical-result flagging |
| `backend/test_notifications.py` | Critical-result notifications |
| `backend/test_hl7_parser.py` | HL7 parsing and merging results into tests |
| `backend/test_hl7_parser_unit.py` | Parser-only tests using the sample files |
| `backend/test_conops_machine_format.py` | The ConOps 6.3.5 machine format, and critical flagging on import |
| `backend/test_machine_results.py` | Machine-result failure review |
| `backend/test_machine_results_ingest.py` | Analyzer file uploads |
| `backend/test_machine_results_raw.py` | Raw staging table migration and storage |
| `backend/test_machine_results_unmatched.py` | Unmatched upload listing |
| `backend/test_inventory.py` | Inventory listing, receiving, alerts and removal |
| `backend/test_inventory_usage.py` | Lab manager records supplies used |
| `backend/test_supply_orders.py` | Supply ordering (lab manager) and receiving |
| `backend/test_maintenance.py` | Equipment maintenance logs |
| `backend/test_purchases.py` | Checkout, payment types, signature and receipts |
| `backend/test_reports.py` | Financial, inventory and operational reports and their access rules |
| `backend/test_compliance_report.py` | Compliance (CDC-style) CSV export |
| `backend/test_activity_hooks.py` | Activity-log entries written by each action |
| `backend/test_activity_logs.py` | Activity-log search and filters |
| `backend/test_audit_log.py` | Audit trail pagination |
| `backend/test_specimen_activity_log.py` | Test activity log has the ConOps 6.3.6 fields |
| `backend/test_lab_info.py` | Laboratory information storage and permissions |
| `backend/test_portal.py` | Patient portal shows only the patient's own results |
| `backend/test_patient_results.py` | Patient results API and patient account linking |
| `backend/test_result_delivery.py` | Releasing validated results |
| `backend/test_provider.py` | Provider view shows only their patients' tests |
| `backend/test_external_role_scope.py` | Every staff endpoint refuses patient and provider accounts |

### `e2e/`: end-to-end regression suites

| File | Contents |
| ---- | -------- |
| `e2e/api_regression.py` | Exercises every role and workflow against the running system through the API; each check is tagged with its ConOps/MVP requirement |
| `e2e/ui_regression.py` | Drives the web app in a real browser (Playwright) as every role and walks the key workflows |
| `e2e/requirements.txt` | Python packages the suites need (httpx, playwright) |

### `frontend/`: configuration

| File | Contents |
| ---- | -------- |
| `frontend/Dockerfile` | Builds the frontend image: Node 20, installs dependencies, runs the Vite server on port 5173 |
| `frontend/.dockerignore` | Files left out of the frontend image |
| `frontend/package.json` | Frontend dependencies (React, React Router, Axios, Vite, ESLint) and scripts (`dev`, `build`, `lint`, `preview`) |
| `frontend/package-lock.json` | Exact dependency versions, for reproducible installs |
| `frontend/vite.config.js` | Vite build and dev-server configuration |
| `frontend/eslint.config.js` | Lint rules for the frontend code |
| `frontend/index.html` | HTML page the React app is mounted into |
| `frontend/.env.example` | Example frontend settings (`VITE_API_BASE_URL`) for running outside Docker |
| `frontend/.gitignore` | Frontend files git should not track |
| `frontend/README.md` | Frontend developer guide: running, routing and access control, layout |
| `frontend/public/favicon.svg` | Browser tab icon |

### `frontend/src/`: app entry and shared code

| File | Contents |
| ---- | -------- |
| `frontend/src/main.jsx` | Starts the React app |
| `frontend/src/App.jsx` | All page routes and which roles may open them |
| `frontend/src/index.css` | Global styles and colors |
| `frontend/src/context/AuthContext.jsx` | Signed-in user and token: login, logout, profile reload, role switch |
| `frontend/src/hooks/useAuth.js` | Hook to read the signed-in user |
| `frontend/src/hooks/useCriticalNotifications.js` | Polls critical-result alerts for technicians |
| `frontend/src/utils/roleHome.js` | Home page for each role after sign-in |
| `frontend/src/utils/results.js` | Which roles may enter and validate results |
| `frontend/src/utils/payment.js` | Accepted payment types |
| `frontend/src/utils/pricing.js` | Default test prices used to pre-fill checkout |

### `frontend/src/pages/`: screens

| File | Screen |
| ---- | ------ |
| `frontend/src/pages/Home.jsx` | Public landing page |
| `frontend/src/pages/Login.jsx` | Sign-in |
| `frontend/src/pages/ChangePassword.jsx` | Change password, and "Create your password" at first sign-in |
| `frontend/src/pages/CreateAccount.jsx` | Lab manager creates staff, patient and provider accounts |
| `frontend/src/pages/UnlockUser.jsx` | Lab manager unlocks locked accounts |
| `frontend/src/pages/Patients.jsx` | Patient list, search and registration |
| `frontend/src/pages/PatientDetail.jsx` | One patient's record |
| `frontend/src/pages/PatientEdit.jsx` | Edit a patient (demographics, contact, insurance) |
| `frontend/src/pages/PatientTests.jsx` | A patient's test history |
| `frontend/src/pages/TestIntake.jsx` | Test intake form with presets |
| `frontend/src/pages/TestDetail.jsx` | One test: details, barcode, results and validation |
| `frontend/src/pages/UnmatchedResults.jsx` | Review analyzer results that could not be applied |
| `frontend/src/pages/MachineResults.jsx` | Upload analyzer result files for staging |
| `frontend/src/pages/Inventory.jsx` | Inventory: stock, alerts, supply orders, receiving, removal, lot lookup |
| `frontend/src/pages/EquipmentMaintenance.jsx` | Equipment maintenance history and new entries |
| `frontend/src/pages/Checkout.jsx` | Point-of-sale checkout |
| `frontend/src/pages/PurchaseReceipt.jsx` | View and print a receipt |
| `frontend/src/pages/Reports.jsx` | Reports dashboard (financial, inventory, operational, compliance, audit trail) |
| `frontend/src/pages/ActivityLogs.jsx` | Searchable activity log |
| `frontend/src/pages/LabInfo.jsx` | Laboratory information (edit for lab managers) |
| `frontend/src/pages/PatientPortal.jsx` | Patient portal: the patient's own results and trends |
| `frontend/src/pages/PatientPortalResult.jsx` | Patient portal: one result |
| `frontend/src/pages/ProviderDashboard.jsx` | Provider view: their patients' tests |
| `frontend/src/pages/ProviderTestDetail.jsx` | Provider view: one test |
| `frontend/src/pages/NotFound.jsx` | Page-not-found screen |

### `frontend/src/components/`: reusable UI

| File | Contents |
| ---- | -------- |
| `frontend/src/components/Navbar.jsx` | Top navigation for staff (links per role, alerts, role switcher for lab managers) |
| `frontend/src/components/ProtectedRoute.jsx` | Requires sign-in; sends first-login users to create their password |
| `frontend/src/components/RoleRoute.jsx` | Limits a group of pages to certain roles |
| `frontend/src/components/AuthLayout.jsx` | Card layout for sign-in and account pages |
| `frontend/src/components/PatientList.jsx` | Patient table with search |
| `frontend/src/components/DeleteConfirmModal.jsx` | Confirmation dialog before deleting a patient |
| `frontend/src/components/BarcodePrintButton.jsx` | Prints a specimen barcode once (specimen collectors) |
| `frontend/src/components/CriticalResult.jsx` | Critical badge, button and detail dialog |
| `frontend/src/components/CriticalNotifications.jsx` | Critical results section of the Alerts popup |
| `frontend/src/components/InventoryNotificationModal.jsx` | Alerts popup (low stock, expiring supplies, critical results) |
| `frontend/src/components/LowStockBanner.jsx` | Low-stock list |
| `frontend/src/components/ExpiringSoonAlert.jsx` | Supplies expiring within 30 days |
| `frontend/src/components/InventoryRemovalForm.jsx` | Remove an inventory item with a reason |
| `frontend/src/components/LotLookup.jsx` | Look up supplies and tests by lot or batch number |
| `frontend/src/components/SupplyOrders.jsx` | Supply orders: order (lab manager), receive, cancel |
| `frontend/src/components/RecordUsageModal.jsx` | Lab manager records supplies used |
| `frontend/src/components/HL7ImportModal.jsx` | Paste or upload analyzer results and apply them to tests |
| `frontend/src/components/CheckoutForm.jsx` | Cart, payment type and signature form |
| `frontend/src/components/PaymentTypeSelector.jsx` | Cash / debit / credit selector |
| `frontend/src/components/SignaturePad.jsx` | Drawn customer signature |
| `frontend/src/components/PointOfSaleModal.jsx` | Checkout dialog opened from a patient's record |
| `frontend/src/components/ResultTrendChart.jsx` | Chart of a test's results over time with the normal range |
| `frontend/src/components/Icons.jsx` | SVG icons |
| `frontend/src/components/Hero.jsx` | Landing page: header section |
| `frontend/src/components/Features.jsx` | Landing page: features section |
| `frontend/src/components/Benefits.jsx` | Landing page: benefits section |
| `frontend/src/components/Roles.jsx` | Landing page: roles section |
| `frontend/src/components/CTA.jsx` | Landing page: call-to-action section |
| `frontend/src/components/Footer.jsx` | Landing page footer |
| `frontend/src/components/reports/FinancialReportView.jsx` | Financial report tab |
| `frontend/src/components/reports/InventoryReportView.jsx` | Inventory report tab |
| `frontend/src/components/reports/OperationalReportView.jsx` | Operational report tab (turnaround, machines, maintenance) |
| `frontend/src/components/reports/ComplianceReportView.jsx` | Compliance export tab |
| `frontend/src/components/reports/AuditTrailView.jsx` | Audit trail tab |

### `frontend/src/services/`: API calls

| File | Calls |
| ---- | ----- |
| `frontend/src/services/api.js` | Shared HTTP client (adds the sign-in token); login, logout, register, patients |
| `frontend/src/services/auth.js` | Change password, locked users, unlock |
| `frontend/src/services/patients.js` | Patient search, create, delete |
| `frontend/src/services/tests.js` | Tests, physicians, instruments, HL7 import |
| `frontend/src/services/inventory.js` | Inventory, alerts, receiving, removal, lot lookup, supply orders, usage |
| `frontend/src/services/maintenance.js` | Maintenance logs |
| `frontend/src/services/notifications.js` | Critical-result notifications |
| `frontend/src/services/machineResults.js` | Unmatched analyzer results |
| `frontend/src/services/machineResultUploads.js` | Analyzer file uploads |
| `frontend/src/services/activityLogs.js` | Activity log |
| `frontend/src/services/reports.js` | Reports and audit trail |
| `frontend/src/services/labInfo.js` | Laboratory information |
| `frontend/src/services/portal.js` | Patient portal |
| `frontend/src/services/provider.js` | Provider view |

### `frontend/src/styles/`: page styles

| File | Styles for |
| ---- | ---------- |
| `frontend/src/styles/auth.css` | Sign-in and account pages |
| `frontend/src/styles/landing.css` | Landing page |
| `frontend/src/styles/patients.css` | Patients, tests, intake, inventory and shared forms/modals |
| `frontend/src/styles/critical.css` | Critical-result badges and dialogs |
| `frontend/src/styles/machine-results.css` | Unmatched machine results page |
| `frontend/src/styles/machine-result-uploads.css` | Machine result upload page |
| `frontend/src/styles/reports.css` | Reports dashboard |
| `frontend/src/styles/portal.css` | Patient portal |
| `frontend/src/styles/provider.css` | Provider view |

## Feature reference

### JWT utilities

`backend/app/security.py` provides `create_access_token(sub, role, expires_delta=None)`
and `decode_access_token(token)`. Decoding verifies the HS256 signature, requires
non-empty string `sub` and `role` claims and an integer `exp`, and rejects expired
tokens (including at the exact expiration time). Catch `jwt.ExpiredSignatureError`
for expiration or `jwt.InvalidTokenError` for any invalid token.

Set a private, randomly generated `SECRET_KEY` in the backend environment.
`ACCESS_TOKEN_EXPIRE_MINUTES` sets the default lifetime (30 minutes); the legacy
`ACCESS_TOKEN_MINUTES` setting is also supported, with the former taking precedence.
Creation accepts an optional `datetime.timedelta` lifetime of at least one second.

### JWT keys for local testing

There is no API key to request or account to register. JWTs use HS256, which uses
one secret for both signing and verification. Each teammate can generate their
own secret for their local backend.

From the project root, generate a secret:

```sh
openssl rand -hex 32
```

Keep the secret local; do not commit or share it. For a backend running directly
in your terminal, put it in `backend/.env` as `SECRET_KEY=...`; starting the app
(`uvicorn app.main:app`) loads that file. Scripts that import `app.security` on
its own, without going through `app.main` or `app.database`, don't load `.env`;
for those, export it in your shell:

```sh
export SECRET_KEY='paste_your_generated_value_here'
```

Under Docker, `SECRET_KEY` comes from `docker-compose.yml` instead. Keep the same
secret between runs if you want existing tokens to remain valid. Changing the
secret invalidates tokens signed with the previous value.

#### Get a token for testing

With the backend running, use the temporary technician account:

```sh
curl -X POST http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"tech@example.com","password":"changeme123"}'
```

The response includes `access_token` and `token_type`. You can also try
`POST /auth/login` at http://localhost:8000/docs. The secret stays on the backend;
clients use the returned token. For a shared backend, teammates should log in
to that backend to get tokens; tokens created with a different local secret
will fail verification. These sample credentials are for local development only.

### Automatic inventory deduction

Submitting test intake (`POST /tests`) deducts the quantities configured in
`backend/app/inventory.py` for that test name. Supply lists cover every Test
Intake preset (CBC, Lipid Panel, CMP, Hemoglobin A1c, Urinalysis, TSH, Tissue
Biopsy) and common abbreviations; startup seeds working stock for each
(`STANDARD_STOCK` in `backend/app/seed.py`). Add a supply list before offering
another test type; unconfigured names return 422.

Unexpired lots are consumed in expiration order, with undated lots last. A lot
expiring today is eligible, consistent with the availability endpoint. Insufficient
stock returns 409 and rolls back the entire order. Test creation, stock changes,
and per-lot activity records commit together. Duplicate report/sample submissions
cannot deduct twice. Editing, completing, or deleting a test does not consume
more inventory or restore supplies already used. No database migration is needed.

### Raw machine-result staging migration

`machine_results_raw` stores incoming analyzer text before matching or processing.
Its basic fields are `id`, required `source` and `raw_payload`, optional
`message_id`, database-generated `received_at`, `status` (defaults to `pending`;
allowed values: `pending`, `processed`, `failed`), and optional `error_message`.
A `(status, received_at)` index supports pending-message retrieval. Message IDs
are not unique: staging preserves repeated deliveries for later processing.
No patient/test foreign keys or import endpoint are introduced by this ticket.

The backend automatically applies pending Alembic migrations during application
startup, before serving requests. Already-applied revisions are skipped. Rebuild
once after pulling this dependency change:

```sh
docker compose up -d --build backend
```

For a local Python environment, install `backend/requirements.txt`, then run
from `backend/` with `DATABASE_URL` set for the intended database:

```sh
alembic upgrade head
python -m unittest test_machine_results_raw -v
```

This is the first Alembic revision and manages only the staging table. Existing
application tables retain their legacy startup/migration setup; this revision
can run on either an empty database or an existing application database.
Application startup creates this staging table through Alembic. A migration
failure stops startup so the app cannot serve requests against an outdated schema. Future autogenerated revisions must be reviewed to avoid
accidentally taking ownership of unrelated legacy schema changes.

To roll back this revision (deletes all staged results), stop the backend first.
The next normal startup will apply it again:

```sh
docker compose stop backend
docker compose run --rm --no-deps backend alembic downgrade base
```

### Upload machine results

`POST /machine-results/ingest` accepts authenticated laboratory staff uploads as
`multipart/form-data`, using FastAPI's file-upload support
([documentation](https://fastapi.tiangolo.com/tutorial/request-files/)).

```sh
curl -X POST http://localhost:8000/machine-results/ingest \
  -H "Authorization: Bearer $TOKEN" \
  -F 'file=@results.txt' \
  -F 'source=analyzer-1' \
  -F 'message_id=optional-message-id'
```

`file` is required; `source` defaults to `hl7_analyzer` and `message_id` is
optional. Files must be UTF-8 text (a UTF-8 BOM is accepted), at most 5 MiB,
containing results supported by the existing HL7-lite parser: BARCODE pipe
records, OBR/OBX segments, or BARCODE/RESULT key-value records. Each parsed
record must have a barcode and a finite numeric or non-empty text result.
The parser ignores unrecognized lines, including message headers and comments;
this endpoint does not provide strict full-HL7 validation.

A successful request returns HTTP 201 with `id`, staging `status` (`pending`),
`record_count`, and parsed `records`. One staging row preserves the entire
decoded file, including its line endings (the optional BOM is removed).
Parsed fields are returned rather than stored in separate columns. Repeated
uploads are retained as separate rows. Matching and updating clinical test
records are separate from this endpoint.

Invalid content returns 422, oversized files return 413, and unauthenticated or
unauthorized requests return 401/403. Failed inserts are rolled back. Rebuild
the backend once to install the new multipart-upload dependency:

```sh
docker compose up -d --build backend
```

Run the focused tests from `backend/`:

```sh
python -m unittest test_machine_results_ingest test_machine_results_raw -v
```

### List unmatched machine-result uploads

`GET /machine-results/unmatched` returns pending staging uploads for authenticated
laboratory staff. With the current staging schema, "unmatched" means awaiting
matching/processing (`status=pending`); it does not indicate that a matching test
search has already failed. Processed and failed uploads are excluded.

```sh
curl 'http://localhost:8000/machine-results/unmatched?limit=20&offset=0' \
  -H "Authorization: Bearer $TOKEN"
```

The response contains `total` (all pending uploads), `limit`, `offset`, and
`items`. Each item includes `id`, `source`, `message_id`, `raw_payload`,
`received_at`, `status`, and `error_message`. Items represent whole uploaded files,
not individual parsed observations. Results are ordered oldest first, with ID
as the tie-breaker. `limit` defaults to 20 (range 1–100); `offset` defaults to 0
and must be nonnegative. Empty pages return `items: []`. Listing does not change
staging status or clinical test records. No new migration is required.

Run the focused listing tests from `backend/`:

```sh
python -m unittest test_machine_results_unmatched -v
```

### Machine output examples and parser tests

Synthetic upload samples for all three supported formats, plus an invalid sample,
are in [`backend/samples/machine_results`](backend/samples/machine_results/README.md).
Pure parser tests require only Python's standard library; from `backend/`, run:

```sh
python3 -m unittest test_hl7_parser_unit -v
```

### Machine result upload screen

Sign in as a lab technician (or lab manager), then choose **Machine Results**
in the navigation, or open `/machine-results`. Select a UTF-8 `.txt` or `.hl7`
file up to 5 MiB, enter the analyzer source (defaults to `hl7_analyzer`), optionally
enter a message ID, and choose **Upload results**. Successful uploads show the
staging ID, parsed record count, and result preview. Files remain pending matching;
this screen does not merge results into clinical tests. Empty/oversized files are
blocked locally; content validation and permissions remain enforced by the API.

The upload/staging workflow and import-failure review workflow coexist:
`/machine-results` uploads files and `/machine-results/unmatched` lists pending
staging batches; `/unmatched-results` reviews individual unmatched/duplicate
failures created by the existing HL7 import. The failure review API remains at
`/machine-results/failures`. Staging does not create or resolve import failures.

## Compliance report export (CDC-style)

`GET /reports/compliance` downloads `compliance-report.csv` for authenticated lab
managers (`lab_manager` or the existing `manager` alias). Other roles receive
403; requests without a token receive 401. No database migration is needed.

```sh
curl 'http://localhost:8000/reports/compliance?start_date=2026-12-01&end_date=2026-12-04' \
  -H "Authorization: Bearer $TOKEN" \
  -o compliance-report.csv
```

Both date filters are optional and apply to **report_datetime**, using inclusive
UTC calendar days. Invalid dates or a start after the end return 422. The export
contains completed and validated tests only, ordered by report timestamp then
internal test ID; pending tests are excluded. All matching rows are exported,
without pagination. Empty results still include the column header.

Columns, in order:

```text
report_id,report_datetime,patient_id,patient_first_name,patient_last_name,patient_date_of_birth,patient_sex,sample_id,sample_type,collection_datetime,test_name,result_numeric,result_text,units,reference_range_low,reference_range_high,reference_range_text,status,results_received_datetime,is_critical,ordering_physician
```

Timestamps include the UTC offset, dates use ISO format, and missing values are
blank. CSV quoting preserves commas, quotes, and newlines. Formula-like text is
prefixed with an apostrophe for spreadsheet safety; numeric results retain their
sign and precision. Responses use `Cache-Control: no-store`. The CSV is assembled
in memory, so large historical exports should use bounded date ranges.

This is a project-defined CDC-style laboratory results export, not a certified
CDC submission format. It exports all finalized test types without inferring
which conditions are reportable. The current schema has no LOINC/SNOMED codes,
reportable-condition mapping, or reporting-facility identifiers; an agency-specific
submission requires its supplied template and those mappings. The endpoint does
not submit data to an external agency or change test records.

Run the endpoint tests from `backend/`:

```sh
.venv/bin/python -m unittest test_reports -v
```

## Audit log API

`GET /audit-log` reads the existing activity audit trail for authenticated lab
managers (`lab_manager` or `manager`). No migration is needed. It returns:

```json
{"total": 0, "limit": 100, "offset": 0, "items": []}
```

`total` counts all matching records before pagination. `items` contains `id`,
`user_id`, `username`, `email`, `action`, `resource_type`, `resource_id`, `details`,
and `timestamp`. JSON details are decoded; legacy plain text remains text.
System entries without a user are included with null user fields. Timestamps
include a timezone. Records are ordered by timestamp descending, then ID descending.

Supported query parameters (filters combine with AND):

| Parameter | Behavior |
| --- | --- |
| `search` | Case-insensitive substring across action, resource type/ID, details, username, email; max 200 characters; `%` and `_` are literal |
| `user_id` | Exact integer user ID |
| `action` | Exact action name |
| `resource_type` | Exact resource type, e.g. `patient` |
| `resource_id` | Exact resource ID |
| `date` | Single calendar day; cannot combine with start/end dates |
| `start_date`, `end_date` | Inclusive calendar dates; either may be omitted; end must be before `9999-12-31` |
| `tz_offset` | JS `getTimezoneOffset()` minutes, -840 to 840; defaults to 0 (UTC); Arizona is 420 |
| `limit` | Page size, 1–500; default 100 |
| `offset` | Number of matching records to skip; default 0, minimum 0 |

```sh
curl 'http://localhost:8000/audit-log?action=patient_created&limit=20&offset=0' \
  -H "Authorization: Bearer $TOKEN"
```

Use `offset=20` for the next page of 20. Out-of-range pages return empty `items`
with the matching total. Concurrent new records can shift offset-based pages.
Missing authentication returns 401, unauthorized roles return 403, and invalid
query parameters return 422. `/activity-logs` continues to return its original
list response and shares the same filtering logic, including resource filters.

From `backend/`, run:

```sh
.venv/bin/python -m unittest test_audit_log test_activity_logs test_reports -v
```

## Reports dashboard

Sign in as a lab manager (`lab_manager` or `manager`) and choose **Reports** in
navigation, or open `/reports`. The dashboard defaults to the last 30 UTC days,
including today. Set start/end dates or choose **Last 7 days**, **Last 30 days**,
or **All time**, then choose **Apply filters**. Either date can be blank.
Reversed ranges are rejected. The applied period is shown above the report cards;
downloads are disabled while date edits are unapplied.

**Download compliance CSV** uses the applied dates with `/reports/compliance`.
The audit card shows the matching entry count from `/audit-log` and provides
loading, empty, error, and retry states. Compliance dates filter report timestamps;
audit dates filter activity timestamps. **Open activity logs** opens the existing
log viewer, which maintains its own filters. Other roles see an access message
when visiting `/reports` directly; the backend also enforces permissions.

Manual checks: verify presets and open-ended ranges, reject a reversed range,
apply a period with no audit records, download a CSV and compare its dates with
the applied period, and check the page at a narrow/mobile width. Stop the backend
to verify audit error/retry and export error messages.

Frontend checks, from `frontend/`:

```sh
npm run build
npx eslint src/pages/Reports.jsx src/services/reports.js src/App.jsx src/components/Navbar.jsx
```

## Deliver a validated result

`POST /results/{id}/deliver` accepts the integer **test ID** (the same ID used by
`GET /tests/{id}`), with no request body. Lab managers (`lab_manager` or `manager`)
and pathologists may deliver results. These role and validation rules are project
implementation choices; a result must have `status=validated` and a numeric value
(including zero) or nonblank text.

```sh
curl -X POST 'http://localhost:8000/results/2/deliver' \
  -H "Authorization: Bearer $TOKEN"
```

A successful response is HTTP 200:

```json
{
  "result_id": 2,
  "portal_available": true,
  "delivered_at": "2026-12-04T20:00:00Z",
  "delivered_by_id": 1,
  "email_status": "stubbed",
  "already_delivered": false
}
```

Delivery persists portal availability, the UTC release timestamp, releasing user,
and email stub status on the test, together with a `result_delivered` audit entry
in one transaction. Existing test GET responses expose those fields. Repeating a
request returns the original metadata with `already_delivered=true`, without
another audit entry or email attempt. PostgreSQL locks the result row to serialize
concurrent delivery requests; automated tests use SQLite and check sequential retries.

`email_status=stubbed` means the patient has a nonblank email address and the
notification integration was simulated. `skipped_no_email` means no address was
available. **No email is sent or queued**, and no result content or patient email
is included in the delivery audit entry. Adding an address later does not trigger
email on a repeated delivery request.

Portal availability is persisted metadata consumed by the patient results API
described below. A patient-facing portal UI is not included.
Editing result values, status, or test name through `PUT /tests/{id}` clears the
release metadata and records `result_delivery_revoked`; explicitly deliver the
corrected validated result again. Delivery itself does not change clinical status.

Missing results return 404, unvalidated/empty results return 409, missing tokens
return 401, and unauthorized roles return 403. Restart the backend after pulling:
the existing legacy startup schema updater adds these test columns and defaults
existing records to unavailable. No manual Alembic command is required for these
legacy-managed columns.

```sh
docker compose restart backend
```

Run delivery and regression tests from `backend/`:

```sh
.venv/bin/python -m unittest test_result_delivery test_test_intake test_critical_results test_machine_results test_activity_hooks test_reports test_audit_log test_activity_logs -v
```

## Patient results API

`GET /results/mine` requires a patient account and returns only that account's
linked patient record's **validated, delivered** results (`portal_available=true`
and a non-null delivery timestamp). Ownership comes from `users.patient_id`,
never a supplied query parameter or an email match. Matching email addresses do
not grant access. Staff roles receive 403; missing/invalid authentication receives
401; a patient account without a link receives 403.

Restart the backend to add the nullable patient link using the legacy startup
schema updater. Existing accounts remain unlinked; patient ownership is never
automatically inferred. A manager can provision a linked account using the existing
`POST /auth/register` endpoint (use an existing patient record ID):

```sh
curl -X POST 'http://localhost:8000/auth/register' \
  -H "Authorization: Bearer $MANAGER_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"username":"patient_portal","email":"patient@example.com","password":"replace-with-a-private-password","role":"patient","patient_id":1}'
```

Only patient-role registrations may include `patient_id`; nonexistent records
return 404. The development `/auth/switch-role` utility is limited to lab
manager accounts.
Link changes for existing accounts are not exposed by this ticket.

Log in with the patient account using `POST /auth/login`, then use its token:

```sh
curl 'http://localhost:8000/results/mine?limit=20&offset=0' \
  -H "Authorization: Bearer $PATIENT_TOKEN"
```

The response is `{ "total": 0, "limit": 20, "offset": 0, "items": [] }` when
there are no released results. `total` counts matching results before pagination.
`limit` defaults to 20 (1–100), and `offset` defaults to 0 (nonnegative). Results
are ordered by delivery timestamp descending, then test ID descending. Patients
cannot select another patient by sending `patient_id`. Revoked releases and
pending/completed-but-unvalidated results are excluded.

Each item contains `id`, `report_id`, `test_name`, `sample_type`,
`collection_datetime`, `result_numeric`, `result_text`, `units`,
`reference_range_low`, `reference_range_high`, `reference_range_text`, `status`,
`is_critical`, and `delivered_at`. Decimal numeric fields serialize as strings to
preserve precision; timestamps include a timezone. Internal notes, billing fields,
and staff identifiers are excluded. Responses use `Cache-Control: no-store`.

From `backend/`, run the focused ownership and provisioning tests:

```sh
.venv/bin/python -m unittest test_patient_results test_result_delivery -v
```

## Integration contract (EHR and accounting)

Contract version: **v0**. These endpoints are stubs (SXFT5-228). They check the
user's role and the request body, then return `501 Not Implemented`. The paths,
bodies and roles below will stay the same when the real integration is built.
All endpoints need a Lab Manager token (`Authorization: Bearer <token>`).

| Method | Path | Direction | Purpose |
|---|---|---|---|
| GET | `/integrations/status` | — | Which integrations are on (both `false` for now). Returns 200. |
| GET | `/integrations/ehr/patients/{patient_id}` | CLMS → EHR | EHR pulls a patient's demographics and insurance. |
| POST | `/integrations/ehr/orders` | EHR → CLMS | EHR sends a new lab order; will create a pending test. |
| POST | `/integrations/ehr/results` | CLMS → EHR | Send a validated test result to the EHR. |
| POST | `/integrations/accounting/transactions` | CLMS → accounting | Send purchases and refunds for a date range. |

Request bodies:

```json
// POST /integrations/ehr/orders
{ "external_order_id": "EHR-1001", "patient_id": 1, "test_name": "CBC",
  "physician_name": "Dr. Grey", "notes": null }

// POST /integrations/ehr/results
{ "test_id": 42 }

// POST /integrations/accounting/transactions  (dates inclusive, YYYY-MM-DD)
{ "start": "2026-12-01", "end": "2026-12-31" }
```

Responses:

- `501` (stub): `{"detail": {"status": "not_implemented", "integration": "ehr", "operation": "import_order", "contract_version": "v0"}}`
- `422`: body is missing a field or has the wrong type
- `401` / `403`: no token, or the user is not a Lab Manager
- Once built, the POST endpoints will return `202 Accepted`.

## Reports

Dates are inclusive UTC days (`YYYY-MM-DD`). `start` after `end` returns 400.

| Endpoint | Roles | What it shows |
|---|---|---|
| `GET /reports/financial?start=&end=` | Lab Manager, Billing | Gross sales, refunds, net revenue, totals by payment method and by day |
| `GET /reports/inventory?start=&end=` | Lab Manager | Supplies received, used and removed per item (from the activity log), plus current low-stock, expiring-soon (30 days) and expired lots |
| `GET /reports/operational` (optional `start`/`end`) | Lab Manager | Turnaround time (collection → results received, in hours) overall and per test, and per-machine tests run, completion rate, turnaround and maintenance status |
