import secrets
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dormito.database import engine, get_db
from main import app


@pytest.fixture
def database() -> Iterator[Session]:
    with engine.connect() as connection, connection.begin() as transaction:
        # Коммиты внутри теста освобождают SAVEPOINT, а его данные откатятся целиком.
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as session:
            yield session
        transaction.rollback()


@pytest.fixture
def api_client(
    database: Session, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    def get_test_db() -> Iterator[Session]:
        # Запросы используют разные сессии в общей транзакции теста.
        with Session(
            bind=database.get_bind(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def password() -> str:
    return secrets.token_urlsafe(24)
