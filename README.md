# SFWE 403



**Requirements**

 * Docker Desktop 
 * Git




 Confirm that docker is installed
 ```
 docker --version 
 docker compose version
```

 ## Setup
 1. Clone the repo 
 ```
git clone<repo-url>
cd clinical-lab-management-system
```
 2. Make sure Docker Desktop is open and running

 3. Start everything
```
 docker compose up -d
```
 This builds and start the backend, frontend, and database together

The Compose configuration includes a placeholder `SECRET_KEY` for local testing.
See below for generating your own secret when testing directly in a terminal.

## Tests table migration

After starting the application with `docker compose up -d`, run:

```sh
docker compose exec backend python -m app.migrate_tests
```

This creates `physicians`, `instruments`, and `tests` if absent, including the
required `tests.patient_id` foreign key to `patients.id`. Existing rows are
preserved, and the command can be run again safely. The `patients` and `users`
tables must already exist. An incompatible existing `tests` table causes an
explicit error rather than silently leaving the foreign key missing.

## Application URLs

* Frontend: http://localhost:5173/
* Backend: http://localhost:8000
* API Docs: http://localhost:8000/docs
* Health Check: http://localhost:8000/health
* DB Check: http://localhost:8000/db-check




## Create an account

Choose **Create account** in the main navigation or on the sign-in page.
Sign up with your email and a password of at least 8 characters (at most 72 UTF-8
bytes), then sign in with those credentials. Public signup creates a technician
account. Other roles are assigned through the existing lab manager registration
endpoint, `POST /auth/register`; public signup uses `POST /auth/signup`.

## Common Docker commands (All in the terminal)


Start everything 
```
Docker compose up -d 
```
Stop everything
```
docker compose down
```
View logs(all)
```
docker compose logs
```
View logs (one service)
```
docker compose logs <service>
```
Check running containers
```
docker compose ps
```
Rebuild after dependency changes
```
docker compose up -d --build
```

## **Notes**
 
Code changes in the backend and frontend should auto-reload. 

Rebuild only when you add a new package(requirements.txt or package.json changes)

## JWT utilities

`backend/app/security.py` provides `create_access_token(sub, role, expires_delta=None)`
and `decode_access_token(token)`. Decoding verifies the HS256 signature, requires
non-empty string `sub` and `role` claims and an integer `exp`, and rejects expired
tokens (including at the exact expiration time). Catch `jwt.ExpiredSignatureError`
for expiration or `jwt.InvalidTokenError` for any invalid token.

Set a private, randomly generated `SECRET_KEY` in the backend environment.
`ACCESS_TOKEN_EXPIRE_MINUTES` sets the default lifetime (30 minutes); the legacy
`ACCESS_TOKEN_MINUTES` setting is also supported, with the former taking precedence.
Creation accepts an optional `datetime.timedelta` lifetime of at least one second.

## JWT keys for local testing

There is no API key to request or account to register. JWTs use HS256, which uses
one secret for both signing and verification. Each teammate can generate their
own secret for their local backend.

From the project root, generate a secret:

```sh
openssl rand -hex 32
```

Keep the secret local; do not commit or share it. For a backend running directly
in your terminal, copy the generated value into the following command before
starting it or importing the utilities:

```sh
export SECRET_KEY='paste_your_generated_value_here'
```

The backend does not automatically load `backend/.env`; setting a value there
alone will not configure a directly launched Python process. Keep the same
secret between runs if you want existing tokens to remain valid. Changing the
secret invalidates tokens signed with the previous value.

### Get a token for testing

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

## Automatic inventory deduction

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

## Raw machine-result staging migration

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

## Upload machine results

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

## List unmatched machine-result uploads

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

## Machine output examples and parser tests

Synthetic upload samples for all three supported formats, plus an invalid sample,
are in [`backend/samples/machine_results`](backend/samples/machine_results/README.md).
Pure parser tests require only Python's standard library; from `backend/`, run:

```sh
python3 -m unittest test_hl7_parser_unit -v
```

## Machine result upload screen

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
