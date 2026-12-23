"""add login_attempts

Revision ID: a1c2e3f40506
Revises: 3901dbbc15da
Create Date: 2026-12-23 18:40:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1c2e3f40506"
down_revision: Union[str, None] = "3901dbbc15da"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_ip", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_login_attempts_source_ip"), "login_attempts", ["source_ip"]
    )
    op.create_index(
        op.f("ix_login_attempts_created_at"), "login_attempts", ["created_at"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_login_attempts_created_at"), table_name="login_attempts")
    op.drop_index(op.f("ix_login_attempts_source_ip"), table_name="login_attempts")
    op.drop_table("login_attempts")
