"""Phase 12 hardening: delivery_receipts table and outbox lease columns.

Revision ID: 0002_phase12_hardening
Revises: 0001_initial_schema
Create Date: 2026-12-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_phase12_hardening"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # Add lease columns to outbox_events if not already present (safe expand migration)
    existing_cols = {col["name"] for col in inspector.get_columns("outbox_events")}
    if "lease_owner" not in existing_cols:
        op.add_column("outbox_events", sa.Column("lease_owner", sa.String(128), nullable=True))
    if "lease_expires_at" not in existing_cols:
        op.add_column(
            "outbox_events",
            sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "claimed_at" not in existing_cols:
        op.add_column(
            "outbox_events",
            sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        )

    # Create delivery_receipts table explicitly
    if "delivery_receipts" not in inspector.get_table_names():
        op.create_table(
            "delivery_receipts",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "tenant_id",
                sa.String(36),
                sa.ForeignKey("organisations.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column(
                "incident_id",
                sa.String(36),
                sa.ForeignKey("incidents.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("notification_id", sa.String(36), nullable=True),
            sa.Column("stage", sa.String(40), nullable=False),
            sa.Column("channel", sa.String(32), nullable=False, server_default="SYSTEM"),
            sa.Column("provider_ref", sa.String(128), nullable=True),
            sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("detail", sa.String(500), nullable=False, server_default=""),
            sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        )

    # Safe forward data migration: normalise legacy SERVER_RECEIVED -> EVENT_PERSISTED
    op.execute(
        sa.text(
            "UPDATE incidents SET delivery_state = 'EVENT_PERSISTED' "
            "WHERE delivery_state = 'SERVER_RECEIVED'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE incidents SET delivery_state = 'TRANSPORT_ACCEPTED' "
            "WHERE delivery_state = 'RESPONDER_NOTIFIED'"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "delivery_receipts" in inspector.get_table_names():
        op.drop_table("delivery_receipts")

    # Preserve data safely: only revert status strings on downgrade
    op.execute(
        sa.text(
            "UPDATE incidents SET delivery_state = 'SERVER_RECEIVED' "
            "WHERE delivery_state = 'EVENT_PERSISTED'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE incidents SET delivery_state = 'RESPONDER_NOTIFIED' "
            "WHERE delivery_state = 'TRANSPORT_ACCEPTED'"
        )
    )
