from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Role(StrEnum):
    RESIDENT = "resident"
    DUTY = "duty"


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            values_callable=lambda roles: [role.value for role in roles],
            name="user_role",
            native_enum=False,
            create_constraint=True,
            length=16,
        )
    )


class AccessSession(Base):
    __tablename__ = "access_sessions"
    __table_args__ = (Index("ix_access_sessions_user_expiry", "user_id", "expires_at"),)

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="joined")


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        Index("ix_tickets_author_id", "author_id", "id"),
        Index("ix_tickets_status_id", "status", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    # Заявки из первой ревизии могли появиться без автора и места.
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_tickets_author_id", ondelete="RESTRICT")
    )
    location: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[TicketStatus] = mapped_column(
        Enum(
            TicketStatus,
            values_callable=lambda statuses: [status.value for status in statuses],
            name="ticket_status",
            native_enum=False,
            create_constraint=True,
            length=16,
        ),
        server_default=TicketStatus.OPEN.value,
    )
