"""add_helpdesk_queues_and_ticket_type

Revision ID: 2500010001
Revises: f151d4840cab
Create Date: 2026-12-12 19:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "2500010001"
down_revision: str | None = "f151d4840cab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("ticket_type", sa.String(length=24), nullable=False, server_default="Incident"),
    )
    op.add_column(
        "incidents",
        sa.Column("queue_name", sa.String(length=60), nullable=False, server_default="General L1"),
    )
    op.create_index("ix_incidents_ticket_type", "incidents", ["ticket_type"], unique=False)
    op.create_index("ix_incidents_queue_name", "incidents", ["queue_name"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_incidents_queue_name", table_name="incidents")
    op.drop_index("ix_incidents_ticket_type", table_name="incidents")
    op.drop_column("incidents", "queue_name")
    op.drop_column("incidents", "ticket_type")
