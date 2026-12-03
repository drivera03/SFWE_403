"""Create the purchases table and add the signature columns (SXFT5-205, SXFT5-208).

Safe to run more than once. Existing data is not changed.

Run from backend/: python -m app.migrate_purchases
"""

from sqlalchemy import inspect, text

from app.database import engine
from app.models.purchase import Purchase

SIGNATURE_COLUMNS = [
    ("signature_confirmed", "BOOLEAN DEFAULT FALSE"),
    ("signature_name", "VARCHAR(200)"),
    ("signed_at", "TIMESTAMP WITH TIME ZONE"),
    ("signature_image", "TEXT"),
]


def migrate_purchases(bind):
    with bind.begin() as connection:
        inspector = inspect(connection)
        missing = [name for name in ("patients", "users") if not inspector.has_table(name)]
        if missing:
            raise RuntimeError(
                "Initialize the application database first; missing tables: "
                + ", ".join(missing)
            )

        # Creates the table only if it doesn't exist yet.
        Purchase.__table__.create(connection, checkfirst=True)

        # A purchases table made before SXFT5-208 won't have the signature columns.
        existing = {column["name"] for column in inspect(connection).get_columns("purchases")}
        for name, column_type in SIGNATURE_COLUMNS:
            if name not in existing:
                connection.execute(text(f"ALTER TABLE purchases ADD COLUMN {name} {column_type}"))


if __name__ == "__main__":
    migrate_purchases(engine)
    print("Purchases migration complete.")