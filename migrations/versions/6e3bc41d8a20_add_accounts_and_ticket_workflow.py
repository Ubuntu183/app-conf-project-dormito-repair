"""Добавить пользователей, сеансы входа и поля заявки."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6e3bc41d8a20"  # pragma: allowlist secret
down_revision: str | Sequence[str] | None = "dce99e7bca41"  # pragma: allowlist secret
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.CheckConstraint("role IN ('resident', 'duty')", name="user_role"),
    )
    op.create_table(
        "access_sessions",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_access_sessions_user_expiry", "access_sessions", ["user_id", "expires_at"]
    )

    op.add_column("tickets", sa.Column("author_id", sa.Integer))
    op.add_column("tickets", sa.Column("location", sa.String(200)))
    op.add_column(
        "tickets",
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
    )
    op.create_foreign_key(
        "fk_tickets_author_id",
        "tickets",
        "users",
        ["author_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ticket_status", "tickets", "status IN ('open', 'in_progress', 'closed')"
    )
    op.create_index("ix_tickets_author_id", "tickets", ["author_id", "id"])
    op.create_index("ix_tickets_status_id", "tickets", ["status", "id"])


def downgrade() -> None:
    op.drop_index("ix_tickets_status_id", table_name="tickets")
    op.drop_index("ix_tickets_author_id", table_name="tickets")
    op.drop_constraint("ticket_status", "tickets", type_="check")
    op.drop_constraint("fk_tickets_author_id", "tickets", type_="foreignkey")
    op.drop_column("tickets", "status")
    op.drop_column("tickets", "location")
    op.drop_column("tickets", "author_id")
    op.drop_index("ix_access_sessions_user_expiry", table_name="access_sessions")
    op.drop_table("access_sessions")
    op.drop_table("users")
