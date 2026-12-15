"""add status to tickets

Revision ID: 1359b6441b29
Revises: dce99e7bca41
Create Date: 2026-12-15 20:58:17.583437

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1359b6441b29"  # pragma: allowlist secret
down_revision: str | Sequence[str] | None = "dce99e7bca41"  # pragma: allowlist secret
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Добавить статус заявки."""
    op.add_column(
        "tickets",
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
    )


def downgrade() -> None:
    """Удалить статус заявки."""
    op.drop_column("tickets", "status")
