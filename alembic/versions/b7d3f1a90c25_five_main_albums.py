"""five main albums: wildlife, abstract and street are folded away

Revision ID: b7d3f1a90c25
Revises: a1c2e3f40506
"""
from alembic import op

revision = "b7d3f1a90c25"
down_revision = "a1c2e3f40506"
branch_labels = None
depends_on = None

MOVES = {"wildlife": "nature", "abstract": "nature", "street": "architecture"}


def upgrade() -> None:
    for table in ("series", "photos"):
        for old, new in MOVES.items():
            op.execute(f"UPDATE {table} SET category = '{new}' WHERE category = '{old}'")


def downgrade() -> None:
    # Which genre a row came from is not recorded, so there is nothing to undo.
    pass
