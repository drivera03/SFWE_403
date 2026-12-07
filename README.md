# SFWE 403 – Clinical Lab Management System

A clinical laboratory management system with a FastAPI + PostgreSQL backend and a
React (Vite) frontend. Laboratory staff manage patients, test orders, machine
results, inventory, equipment maintenance, and billing. Patients and ordering
physicians sign in to their own read-only views of results.

## Contents

- [Requirements](#requirements)
- [Quick start (Docker)](#quick-start-docker)
- [Docker setup in detail](#docker-setup-in-detail)
- [Demo accounts](#demo-accounts)
- [Roles and landing pages](#roles-and-landing-pages)
- [Patient results portal](#patient-results-portal)
- [Provider (ordering physician) view](#provider-ordering-physician-view)
- [Running the tests](#running-the-tests)
- [Database setup and migrations](#database-setup-and-migrations)
- [Project layout](#project-layout) (more in [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md))
- [Feature reference](#feature-reference): JWT, inventory deduction, machine-result upload and staging

## Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (includes Docker Compose v2)
- Git

Confirm Docker is installed:

```sh
docker --version
docker compose version
```

Node.js and Python are only needed if you want to run the frontend or backend
outside Docker (Node 20, Python 3.13 match the containers).

## Quick start (Docker)

1. Clone the repo:

   ```sh
   git clone https://github.com/drivera03/SFWE_403.git
   cd SFWE_403
   ```

2. Make sure Docker Desktop is open and running.

3. Build and start everything:

   ```sh
   docker compose up -d --build
   ```

4. Open http://localhost:5173 and sign in with one of the [demo accounts](#demo-accounts).

The first startup creates the database tables, applies Alembic migrations, and
seeds demo users, physicians, instruments, inventory, and demo results. This
takes a few seconds after the containers start; check progress with
`docker compose logs -f backend`.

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

`docker-compose.yml` defines three services:

| Service    | Container       | Port | Details |
| ---------- | --------------- | ---- | ------- |
| `db`       | `clms_db`       | 5432 | PostgreSQL 16. Data is kept in the `pgdata` named volume. |
| `backend`  | `clms_backend`  | 8000 | FastAPI on Python 3.13, run with `uvicorn --reload`. `./backend` is mounted into the container. |
| `frontend` | `clms_frontend` | 5173 | Vite dev server on Node 20. `./frontend` is mounted; `node_modules` stays inside the container. |

### Environment variables

The Compose file sets everything the stack needs for local development, so no
`.env` file is required to run with Docker.

| Variable | Service | Default in Compose | Purpose |
| -------- | ------- | ------------------ | ------- |
| `DATABASE_URL` | backend | `postgresql+psycopg2://clms_user:yourpassword@db:5432/clms_db` | Database connection |
| `SECRET_KEY` | backend | `your-secret-key-here` | JWT signing secret (placeholder – local only) |
| `ALGORITHM` | backend | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | backend | `30` | Token lifetime |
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

- **Port already in use (5432, 8000, or 5173):** stop the other process (often a
  local Postgres or another dev server), or change the host port in
  `docker-compose.yml`, e.g. `"5433:5432"`.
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
- **All accounts** are created by a lab manager with `POST /auth/register`. The
  `role` is required, and the same password rules apply (8 characters to 72 bytes).
  Patient and physician accounts must be linked to an existing record:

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

## Project layout

```
backend/
  app/
    main.py            FastAPI app, startup (migrations, schema columns, seeding)
    models/            SQLAlchemy models
    schemas/           Pydantic request/response models
    routers/           API endpoints (auth, patients, tests, portal, provider, ...)
    seed.py            Demo data created on startup
  alembic/             Alembic migrations
  samples/             Example machine-result files
  test_*.py            Backend tests
frontend/
  src/
    pages/             Screens (PatientPortal, ProviderDashboard, ...)
    components/        Shared UI (Navbar, ProtectedRoute, RoleRoute, charts, ...)
    services/          API clients
    utils/roleHome.js  Home page for each role
docker-compose.yml     db, backend, frontend services
```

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
`backend/app/inventory.py` for that test name. Current supply lists cover Lipid
Panel, Complete Blood Count, and Urinalysis. Add a supply list before ordering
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
