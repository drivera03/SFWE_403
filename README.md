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
return 404. Public signup rejects patient-link fields. The development
`/auth/switch-role` utility is blocked for patient accounts and linked accounts.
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
