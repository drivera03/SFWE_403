from fastapi import FastAPI
from sqlalchemy import text
from app.database import engine, Base
from app.migrations import upgrade_database
from fastapi.middleware.cors import CORSMiddleware
from app.seed import seed_demo_users
from contextlib import asynccontextmanager
from app.models import user
from app.routers import (
    auth,
    patients,
    tests,
    providers,
    inventory,
    maintenance,
    activity_logs,
    audit_log,
    purchases,
    notifications,
    machine_results,
    machine_results_staging,
    reports,
    results,
    portal,
    provider,
    integrations,
)

def ensure_schema_columns():
    user_columns = [
        ("patient_id", "INTEGER REFERENCES patients(id) ON DELETE SET NULL"),
        ("username", "VARCHAR(100)"),
        ("email", "VARCHAR(255)"),
        ("password_hash", "VARCHAR(255)"),
        ("role", "VARCHAR(50)"),
        ("is_locked", "BOOLEAN DEFAULT FALSE"),
        ("failed_attempts", "INTEGER DEFAULT 0"),
        ("failed_login_attempts", "INTEGER DEFAULT 0"),
        ("locked_until", "TIMESTAMP WITH TIME ZONE"),
        ("physician_id", "INTEGER REFERENCES physicians(id)"),
    ]
    patient_columns = [
        ("name", "VARCHAR(200)"),
        ("dob", "VARCHAR(50)"),
        ("first_name", "VARCHAR(100)"),
        ("last_name", "VARCHAR(100)"),
        ("date_of_birth", "DATE"),
        ("sex", "VARCHAR(20)"),
        ("address", "VARCHAR(200)"),
        ("phone", "VARCHAR(50)"),
        ("email", "VARCHAR(255)"),
        ("insurance_provider", "VARCHAR(200)"),
        ("policy_number", "VARCHAR(100)"),
    ]
    test_columns = [
        ("portal_available", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("delivered_at", "TIMESTAMP WITH TIME ZONE"),
        ("delivered_by_id", "INTEGER"),
        ("delivery_email_status", "VARCHAR(30)"),
        ("is_critical", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("barcode", "VARCHAR(100)"),
        ("barcode_printed", "BOOLEAN DEFAULT FALSE"),
        ("barcode_printed_at", "TIMESTAMP WITH TIME ZONE"),
        ("barcode_printed_by_id", "INTEGER"),
    ]

    physician_columns = [
        ("user_id", "INTEGER REFERENCES users(id)"),
    ]

    purchase_columns = [
        ("signature_confirmed", "BOOLEAN DEFAULT FALSE"),
        ("signature_name", "VARCHAR(200)"),
        ("signed_at", "TIMESTAMP WITH TIME ZONE"),
        ("signature_image", "TEXT"),
    ]

    with engine.connect() as conn:
        for col_name, col_type in user_columns:
            try:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col_name} {col_type};"))
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {col_type};"))
                    conn.commit()
                except Exception:
                    conn.rollback()

        # ADD COLUMN doesn't create the indexes the model declares for these columns.
        for col_name in ("patient_id", "physician_id"):
            try:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_users_{col_name} ON users ({col_name});"))
                conn.commit()
            except Exception:
                conn.rollback()

        for col_name, col_type in patient_columns:
            try:
                conn.execute(text(f"ALTER TABLE patients ADD COLUMN IF NOT EXISTS {col_name} {col_type};"))
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                    conn.execute(text(f"ALTER TABLE patients ADD COLUMN {col_name} {col_type};"))
                    conn.commit()
                except Exception:
                    conn.rollback()

        # Legacy Postgres schemas made older patient fields NOT NULL; drop those constraints
        # to match models/patient.py (nullable=True) and seed_demo_patient_portal/provider.
        for nullable_col in ("name", "dob", "address", "phone", "email", "insurance_provider", "policy_number"):
            try:
                conn.execute(text(f"ALTER TABLE patients ALTER COLUMN {nullable_col} DROP NOT NULL;"))
                conn.commit()
            except Exception:
                conn.rollback()

        for ts_col in ("created_at", "updated_at"):
            try:
                conn.execute(text(f"ALTER TABLE patients ALTER COLUMN {ts_col} SET DEFAULT NOW();"))
                conn.commit()
            except Exception:
                conn.rollback()

        for col_name, col_type in test_columns:
            try:
                conn.execute(text(f"ALTER TABLE tests ADD COLUMN IF NOT EXISTS {col_name} {col_type};"))
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                    conn.execute(text(f"ALTER TABLE tests ADD COLUMN {col_name} {col_type};"))
                    conn.commit()
                except Exception:
                    conn.rollback()

        for col_name, col_type in physician_columns:
            try:
                conn.execute(text(f"ALTER TABLE physicians ADD COLUMN IF NOT EXISTS {col_name} {col_type};"))
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                    conn.execute(text(f"ALTER TABLE physicians ADD COLUMN {col_name} {col_type};"))
                    conn.commit()
                except Exception:
                    conn.rollback()
        try:
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_physicians_user_id ON physicians (user_id);"
            ))
            conn.commit()
        except Exception:
            conn.rollback()

        for col_name, col_type in purchase_columns:
            try:
                conn.execute(text(f"ALTER TABLE purchases ADD COLUMN IF NOT EXISTS {col_name} {col_type};"))
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                    conn.execute(text(f"ALTER TABLE purchases ADD COLUMN {col_name} {col_type};"))
                    conn.commit()
                except Exception:
                    conn.rollback()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # seed the database with demo users if it doesn't exist yet
    upgrade_database()
    # Legacy tables remain startup-managed; staging belongs to Alembic.
    Base.metadata.create_all(bind=engine, tables=[
        table for table in Base.metadata.sorted_tables
        if table.name != "machine_results_raw"
    ])
    ensure_schema_columns()
    seed_demo_users()
    yield

app = FastAPI(lifespan=lifespan)


origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/db-check")
def db_check():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"database": "connected"}


app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(tests.router)
app.include_router(providers.router)
app.include_router(inventory.router)
app.include_router(maintenance.router)
app.include_router(activity_logs.router)
app.include_router(purchases.router)
app.include_router(notifications.router)
app.include_router(machine_results.router)

app.include_router(machine_results_staging.router)
app.include_router(reports.router)
app.include_router(audit_log.router)
app.include_router(results.router)
app.include_router(portal.router)
app.include_router(provider.router)
app.include_router(integrations.router)
