"""Fingerprints of ad texts, and the jobs of each office week by week

Revision ID: f3a91c5d7b20
Revises: e29c8a4f6d13
"""
import sqlalchemy as sa
from alembic import op

revision = "f3a91c5d7b20"
down_revision = "e29c8a4f6d13"
branch_labels = None
depends_on = None


def upgrade():
    found = sa.inspect(op.get_bind())
    if "text_hash" not in {c["name"] for c in found.get_columns("events")}:
        with op.batch_alter_table("events") as batch:
            batch.add_column(sa.Column("text_hash", sa.String(16), nullable=True))
            batch.create_index("ix_events_text_hash", ["text_hash"])
    # The app creates missing tables when it starts, which may be before this.
    if not found.has_table("ad_texts"):
        op.create_table(
            "ad_texts",
            sa.Column("event_id", sa.Integer(), nullable=False),
            sa.Column("text_hash", sa.String(16), nullable=False),
            sa.Column("first_seen_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("event_id", "text_hash"),
            sqlite_with_rowid=False,
        )
    if not found.has_table("office_weeks"):
        op.create_table(
            "office_weeks",
            sa.Column("company", sa.String(200), nullable=False),
            sa.Column("place", sa.String(60), nullable=False),
            sa.Column("role", sa.String(16), nullable=False),
            sa.Column("level", sa.String(16), nullable=False),
            sa.Column("week", sa.Date(), nullable=False),
            sa.Column("jobs", sa.Integer(), nullable=False),
            sa.PrimaryKeyConstraint("company", "place", "role", "level", "week"),
            sqlite_with_rowid=False,
        )


def downgrade():
    op.drop_table("office_weeks")
    op.drop_table("ad_texts")
    with op.batch_alter_table("events") as batch:
        batch.drop_index("ix_events_text_hash")
        batch.drop_column("text_hash")
