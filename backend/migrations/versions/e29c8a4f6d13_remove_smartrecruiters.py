"""Remove the ads read from SmartRecruiters, whose robots.txt excludes robots

Nothing reads these boards any more, so their ads would stay open for ever.

Revision ID: e29c8a4f6d13
Revises: d18b7f3e5c42
"""
from alembic import op

revision = "e29c8a4f6d13"
down_revision = "d18b7f3e5c42"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DELETE FROM events WHERE source_name = 'smartrecruiters'")


def downgrade():
    pass        # the ads are gone; there is nothing to restore
