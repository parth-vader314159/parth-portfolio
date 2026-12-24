"""A photograph can be chosen as a cover

Revision ID: d2b6f4c7e915
Revises: c4e8a2d61f07
"""
import sqlalchemy as sa
from alembic import op

revision = "d2b6f4c7e915"
down_revision = "c4e8a2d61f07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("photos", sa.Column("cover_for", sa.String(10), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("photos") as batch:
        batch.drop_column("cover_for")
