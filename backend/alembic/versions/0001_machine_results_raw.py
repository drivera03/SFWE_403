"""Create the raw machine-result staging table.

Revision ID: 0001_machine_results_raw
Revises: None (legacy tables remain managed by the application)
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_machine_results_raw"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "machine_results_raw",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("message_id", sa.String(200), nullable=True),
        sa.Column("raw_payload", sa.Text(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processed', 'failed')",
            name="ck_machine_results_raw_status",
        ),
    )
    op.create_index(
        "ix_machine_results_raw_status_received_at",
        "machine_results_raw", ["status", "received_at"],
    )


def downgrade():
    op.drop_index("ix_machine_results_raw_status_received_at", table_name="machine_results_raw")
    op.drop_table("machine_results_raw")
