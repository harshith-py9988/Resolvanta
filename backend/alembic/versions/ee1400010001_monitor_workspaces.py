"""Isolate monitoring state and observations by workspace."""
import sqlalchemy as sa

from alembic import op

revision = "ee1400010001"
down_revision = "68621e77941f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("monitor_workspaces",
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("monitored_services.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("workspace", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.Integer(), sa.ForeignKey("incidents.id", ondelete="SET NULL")),
        sa.Column("auto_create_incident", sa.Boolean(), nullable=False),
        sa.Column("failure_threshold", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("current_status", sa.String(30), nullable=False),
        sa.Column("last_status_code", sa.Integer()),
        sa.Column("last_latency_ms", sa.Integer()),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)))
    op.add_column("service_health_checks", sa.Column("workspace", sa.String(64)))
    op.create_index("ix_service_health_checks_workspace", "service_health_checks", ["workspace"])


def downgrade():
    op.drop_index("ix_service_health_checks_workspace", table_name="service_health_checks")
    op.drop_column("service_health_checks", "workspace")
    op.drop_table("monitor_workspaces")
