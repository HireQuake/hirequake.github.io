"""add skills and job_key to events

Both are filled by the next collection, which reads every open posting again.

Revision ID: c94e02d7a631
Revises: b7d21f4c9a10
"""
from alembic import op
import sqlalchemy as sa

revision = "c94e02d7a631"
down_revision = "b7d21f4c9a10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("events", sa.Column("skills", sa.String(length=600), nullable=True))
    op.add_column("events", sa.Column("job_key", sa.String(length=16), nullable=True))
    op.create_index("ix_events_job_key", "events", ["job_key"])
    op.create_index("ix_events_kind_seen", "events", ["kind", "last_seen_at"])
    op.create_index("ix_events_company_kind", "events", ["company", "kind"])


def downgrade() -> None:
    op.drop_index("ix_events_company_kind", table_name="events")
    op.drop_index("ix_events_kind_seen", table_name="events")
    op.drop_index("ix_events_job_key", table_name="events")
    with op.batch_alter_table("events") as table:
        table.drop_column("job_key")
        table.drop_column("skills")
