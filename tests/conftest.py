import secrets
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dormito.accounts import Credentials, add_account
from dormito.database import engine, get_db
from dormito.models import Role
from main import app


@pytest.fixture
def database() -> Iterator[Session]:
    with engine.connect() as connection, connection.begin() as transaction:
        # Коммиты API освобождают SAVEPOINT. Внешняя транзакция откатывает данные теста.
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
        # У API отдельная сессия на запрос, а внешняя транзакция общая для теста.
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


@pytest.fixture
def login_headers(
    api_client: TestClient, password: str
) -> Callable[[str], dict[str, str]]:
    def sign_in(email: str) -> dict[str, str]:
        response = api_client.post(
            "/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 200, response.json()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return sign_in


@pytest.fixture
def resident(
    api_client: TestClient,
    password: str,
    login_headers: Callable[[str], dict[str, str]],
) -> dict[str, str]:
    email = "resident@example.com"
    response = api_client.post(
        "/auth/register", json={"email": email, "password": password}
    )
    assert response.status_code == 201, response.json()
    return login_headers(email)


@pytest.fixture
def other_resident(
    api_client: TestClient,
    password: str,
    login_headers: Callable[[str], dict[str, str]],
) -> dict[str, str]:
    email = "other.resident@example.com"
    response = api_client.post(
        "/auth/register", json={"email": email, "password": password}
    )
    assert response.status_code == 201, response.json()
    return login_headers(email)


@pytest.fixture
def duty(
    database: Session, password: str, login_headers: Callable[[str], dict[str, str]]
) -> dict[str, str]:
    email = "duty@example.com"
    credentials = Credentials.model_validate({"email": email, "password": password})
    assert add_account(database, credentials, Role.DUTY) is not None
    database.commit()
    return login_headers(email)
