"""Keep the number of jobs per skill and week

Revision ID: d18b7f3e5c42
Revises: c94e02d7a631
"""
import sqlalchemy as sa
from alembic import op

revision = "d18b7f3e5c42"
down_revision = "c94e02d7a631"
branch_labels = None
depends_on = None


def upgrade():
    # The app creates missing tables when it starts, which may be before this.
    if sa.inspect(op.get_bind()).has_table("skill_weeks"):
        return
    op.create_table(
        "skill_weeks",
        sa.Column("week", sa.Date(), nullable=False),
        sa.Column("skill", sa.String(60), nullable=False),
        sa.Column("jobs", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("week", "skill"),
    )


def downgrade():
    op.drop_table("skill_weeks")
