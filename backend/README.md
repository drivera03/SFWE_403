# Backend (FastAPI)

The API for the Clinical Lab Management System: FastAPI, SQLAlchemy 2, and
PostgreSQL, with JWT authentication. See the [root README](../README.md) for
Docker setup, demo accounts, and the patient/provider features.

Interactive API docs: http://localhost:8000/docs (when the backend is running).

## Contents

- [Running with Docker](#running-with-docker)
- [Running without Docker](#running-without-docker)
- [Configuration](#configuration)
- [Code layout](#code-layout)
- [Startup sequence](#startup-sequence)
- [Authentication and roles](#authentication-and-roles)
- [API overview](#api-overview)
- [Database schema changes](#database-schema-changes)
- [Tests](#tests)
- [Adding a feature](#adding-a-feature)

## Running with Docker

From the repository root:

```sh
docker compose up -d --build      # first time, or after requirements.txt changes
docker compose logs -f backend    # watch startup
```

The backend runs `uvicorn --reload` with `./backend` mounted at `/app`, so code
changes reload automatically. Run one-off commands inside the container:

```sh
docker compose exec backend python -m unittest discover -p "test_*.py"
docker compose exec backend alembic current
docker compose exec backend bash
```

## Running without Docker

Requires Python 3.13 and a reachable PostgreSQL database. The simplest option is
to keep the Compose database running (`docker compose up -d db`), which publishes
port 5432 on localhost.

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # then set SECRET_KEY (openssl rand -hex 32)
uvicorn app.main:app --reload --port 8000
```

Stop the `backend` container first (`docker compose stop backend`) so port 8000
is free.

`app/database.py` loads `backend/.env` with `python-dotenv` when it is imported,
so starting the app picks it up. Values already exported in your shell take
precedence. A script that imports `app.security` without importing
`app.database` first won't see `.env`, so export `SECRET_KEY` for those.

If `DATABASE_URL` is not set, the app falls back to a local SQLite file
(`./clms.db`). That works for quick experiments, but Postgres is the supported
database.

## Configuration

| Variable | Required | Default | Purpose |
| -------- | -------- | ------- | ------- |
| `DATABASE_URL` | no | `sqlite:///./clms.db` | SQLAlchemy URL, e.g. `postgresql+psycopg2://clms_user:yourpassword@localhost:5432/clms_db` |
| `SECRET_KEY` | **yes** | – | HS256 signing secret. The app refuses to start without it. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | no | `30` | Token lifetime. The legacy `ACCESS_TOKEN_MINUTES` is also read; this one wins. |

Allowed CORS origins are `http://localhost:5173` and `http://127.0.0.1:5173`
(set in `app/main.py`). Add an origin there if the frontend runs elsewhere.

## Code layout

```
backend/
  app/
    main.py                  App, CORS, startup sequence, router registration, /health, /db-check
    database.py              Engine, SessionLocal, Base, get_db dependency
    security.py              Password hashing, JWT create/decode
    dependencies.py          get_current_user, require_role, role groups
    seed.py                  Demo data created on every startup (idempotent)
    models/                  SQLAlchemy models (one file per area)
    schemas/                 Pydantic request/response models
    routers/                 API endpoints (one file per area)
    activity_logger.py       log_activity(): writes ActivityLog rows
    activity_hooks.py        Activity-log hooks for inventory, purchases, results
    inventory.py             Supplies each test type consumes; stock deduction
    barcode.py               Specimen barcode generation
    hl7_parser.py            HL7-lite parser for analyzer output
    hl7_matcher.py           Matches parsed results to tests and merges them
    machine_results.py       Import-failure tracking for machine results
    critical_results.py      Critical-result detection rules
    critical_notifications.py / notifications.py
                             Notifications raised for critical results etc.
    mailer.py                SMTP email (lockout notices to lab managers)
    migrations.py            Alembic upgrade run at startup
    migrate_*.py             One-off schema scripts for older databases
  alembic/                   Alembic environment and revisions
  samples/machine_results/   Example analyzer files for uploads and tests
  seed_data.py               Older standalone seeding script (startup seeding replaces it)
  test_*.py                  Tests
```

## Startup sequence

The FastAPI `lifespan` hook in `app/main.py` runs, in order:

1. `upgrade_database()` applies pending Alembic revisions. A failure stops startup.
2. `Base.metadata.create_all()` creates any missing tables, except those owned by
   Alembic (`machine_results_raw`).
3. `ensure_schema_columns()` adds newer columns to existing tables with
   `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` (for example `users.patient_id`,
   `users.physician_id`) and their indexes.
4. `seed_demo_users()` adds the demo users, physicians, instruments, inventory,
   maintenance logs, and the demo patient/provider data, skipping anything that
   already exists.

## Authentication and roles

- `POST /auth/login` returns a bearer token. Send it as
  `Authorization: Bearer <token>`.
- Tokens are HS256 JWTs with `sub` (user ID), `role`, and `exp`.
- New passwords are hashed with bcrypt; legacy Argon2 hashes still verify.
- Five failed logins lock an account for 15 minutes (HTTP 423); lab managers unlock accounts early
  with `POST /auth/unlock/{user_id}`.

Protect an endpoint with the dependencies in `app/dependencies.py`:

```python
from app.dependencies import get_current_user, require_role, LAB_STAFF_ROLES

@router.get("/thing", dependencies=[Depends(require_role(*LAB_STAFF_ROLES))])
def list_things(...): ...

@router.post("/admin-thing")
def admin_thing(current_user: User = Depends(require_role("lab_manager"))): ...
```

Role groups:

| Group | Roles | Used for |
| ----- | ----- | -------- |
| `LAB_STAFF_ROLES` | `lab_manager`, `specimen_collector`, `technician`, `lab_technician`, `pathologist`, `cashier`, `billing` | Most lab endpoints |
| `BILLING_ROLES` | `cashier`, `billing`, `lab_manager` | Purchases and receipts |
| `patient` | `patient` (account linked via `users.patient_id`) | `/portal` |
| `physician` | `physician` (account linked via `users.physician_id`) | `/provider` |

Patients and physicians are deliberately **not** lab staff. Their endpoints only
return records linked to their own account, and requests for anyone else's
records return 404 so the records' existence isn't revealed.

## API overview

Full request/response details are in `/docs`. Summary by router:

| Prefix | File | Who | What |
| ------ | ---- | --- | ---- |
| `/auth` | `auth.py` | public / signed in / lab manager | Login, logout, register (manager), current user, change password, locked users, unlock, role switch (testing) |
| `/patients` | `patients.py` | lab staff (create: manager, collector) | Patient records CRUD |
| `/tests` | `tests.py` | lab staff | Test intake and updates, physicians, instruments, barcode generation (collector), HL7 parse/import |
| `/machine-results` | `machine_results_staging.py` | lab staff | Upload analyzer files (`/ingest`), list pending uploads (`/unmatched`) |
| `/machine-results/failures` | `machine_results.py` | lab staff | Review and resolve unmatched/duplicate import failures |
| `/inventory` | `inventory.py` | lab staff (receive/delete: restricted) | Stock, low-stock and expiring lists, receiving, availability |
| `/equipment/maintenance`, `/maintenance` | `maintenance.py` | lab staff | Equipment maintenance logs |
| `/purchases` | `purchases.py` | billing roles | Checkout and receipts |
| `/notifications` | `notifications.py` | signed in | Notifications (e.g. critical results), dismiss |
| `/activity-logs` | `activity_logs.py` | lab manager | Audit log with filters |
| `/portal` | `portal.py` | patient | The patient's own results (validated results only) |
| `/provider` | `provider.py` | physician | Tests the physician ordered (final, preliminary, pending) |
| `/health`, `/db-check` | `main.py` | public | Liveness and database connectivity |

Feature details (inventory deduction, machine-result upload and staging, JWT
utilities) are in the root README's
[feature reference](../README.md#feature-reference).

## Database schema changes

The project uses two mechanisms; pick the one that matches the table:

- **Alembic** owns `machine_results_raw` only. For changes to it, add a revision
  under `alembic/versions/` (`alembic revision -m "..."`), review it, and it will
  be applied on the next startup. Review autogenerated revisions carefully so
  they don't take over legacy tables.
- **Everything else** is created from the models at startup. A **new table**
  needs only a new model imported in `app/models/__init__.py`. A **new column on
  an existing table** must also be added to `ensure_schema_columns()` in
  `app/main.py`, because `create_all()` never alters existing tables. Make it
  nullable or give it a default.

One-off scripts for databases created before certain changes (safe to re-run
unless noted):

```sh
python -m app.migrate_tests              # physicians, instruments, tests tables
python -m app.migrate_purchases          # purchases table + signature columns
python -m app.migrate_merge_lab_tests    # one-time: fold old lab_tests into tests
```

## Tests

Tests use `unittest` and FastAPI's `TestClient`. Each module creates its own
in-memory SQLite database and overrides `get_db`, so tests never touch your
Postgres data.

```sh
# All tests (inside Docker)
docker compose exec backend python -m unittest discover -p "test_*.py"

# Specific modules, verbose
docker compose exec backend python -m unittest test_portal test_provider -v

# One test
docker compose exec backend python -m unittest test_register.TestRegister.test_duplicate_email_rejected
```

Locally, run the same commands from `backend/` without the `docker compose exec backend` prefix.

When writing a new test module, follow an existing one such as `test_portal.py`:

1. Set `os.environ["DATABASE_URL"] = "sqlite://"` and a `SECRET_KEY` **before**
   importing anything from `app`.
2. Create a separate engine:
   `create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)`.
3. Create tables in `setUp`, set `app.dependency_overrides[get_db]`, and drop the tables
   and clear the overrides in `tearDown`.
4. Authenticate either by overriding `get_current_user` or by logging in to get a token.

Don't use the shared `SessionLocal`/`engine` from `app.database` in tests. Under
`discover`, another module may already have imported it with the real
`DATABASE_URL`, and your test would write to the development database.

Parser-only tests (`test_hl7_parser_unit.py`) need only the standard library.
Sample analyzer files are in `samples/machine_results/`.

## Adding a feature

A typical new area touches:

1. `app/models/<area>.py` – model; import it in `app/models/__init__.py`.
2. `app/schemas/<area>.py` – request/response models.
3. `app/routers/<area>.py` – `APIRouter(prefix=..., tags=[...])` with
   `require_role` dependencies.
4. `app/main.py` – `app.include_router(<area>.router)`; add new columns on
   existing tables to `ensure_schema_columns()`.
5. `test_<area>.py` – tests as described above.
6. Optional: demo data in `app/seed.py` (keep it idempotent) and docs in the root README.
