from datetime import UTC, datetime, timedelta

import pytest
from psycopg.errors import ForeignKeyViolation
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dormito.models import AccessSession, Role, Ticket, TicketStatus, User


def test_ticket_accepts_data_from_the_first_migration(database: Session) -> None:
    ticket = Ticket(description="Не закрывается окно")
    database.add(ticket)
    database.flush()
    database.refresh(ticket)

    assert ticket.id > 0
    assert ticket.description == "Не закрывается окно"
    assert ticket.status == TicketStatus.OPEN
    assert ticket.author_id is None
    assert ticket.location is None


def test_postgres_protects_the_author_of_a_ticket(database: Session) -> None:
    user = User(email="author@example.com", password_hash="unused", role=Role.RESIDENT)
    database.add(user)
    database.flush()
    database.add(Ticket(description="Течёт кран", location="Кухня", author_id=user.id))
    database.flush()

    with pytest.raises(IntegrityError) as error:
        database.delete(user)
        database.flush()
    assert isinstance(error.value.orig, ForeignKeyViolation)


def test_removing_user_deletes_their_sessions(database: Session) -> None:
    user = User(email="duty@example.com", password_hash="unused", role=Role.DUTY)
    session = AccessSession(
        user=user,
        token_digest="a" * 64,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    database.add(session)
    database.flush()
    database.delete(user)
    database.flush()

    # Читаем строку из PostgreSQL, минуя объекты в памяти сессии.
    database.expunge_all()
    assert database.get(AccessSession, session.token_digest) is None


def test_indexes_cover_ticket_filters_and_session_expiry(database: Session) -> None:
    schema = inspect(database.connection())
    tickets = {tuple(index["column_names"]) for index in schema.get_indexes("tickets")}
    sessions = {
        tuple(index["column_names"]) for index in schema.get_indexes("access_sessions")
    }
    assert {("author_id", "id"), ("status", "id")} <= tickets
    assert ("user_id", "expires_at") in sessions
