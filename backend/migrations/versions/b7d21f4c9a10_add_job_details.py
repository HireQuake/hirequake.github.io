"""add workplace and salary to events

Revision ID: b7d21f4c9a10
Revises: a3c17d90b25e
"""
from alembic import op
import sqlalchemy as sa

revision = "b7d21f4c9a10"
down_revision = "a3c17d90b25e"
branch_labels = None
depends_on = None

COLUMNS = (("workplace", sa.String(length=16)), ("salary_min", sa.Integer()), ("salary_max", sa.Integer()),
           ("salary_currency", sa.String(length=3)), ("salary_period", sa.String(length=8)),
           ("detailed_at", sa.DateTime()))


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("events", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("events") as table:
        for name, _ in reversed(COLUMNS):
            table.drop_column(name)
