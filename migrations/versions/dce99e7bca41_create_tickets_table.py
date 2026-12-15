"""create tickets table

Revision ID: dce99e7bca41
Revises:
Create Date: 2026-12-15 20:42:29.772458

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "dce99e7bca41"  # pragma: allowlist secret
down_revision: str | Sequence[str] | None = None  # pragma: allowlist secret
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Создать минимальную таблицу заявок на ремонт."""
    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("description", sa.Text, nullable=False),
    )


def downgrade() -> None:
    """Удалить таблицу заявок на ремонт."""
    op.drop_table("tickets")
