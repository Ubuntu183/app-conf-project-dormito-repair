import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from dormito.database import get_db
from dormito.models import Role, User
from dormito.security import password_hash
from main import app


def test_registration_normalizes_email_and_hashes_password(
    api_client: TestClient, database: Session, password: str
) -> None:
    response = api_client.post(
        "/auth/register", json={"email": "Resident@EXAMPLE.com", "password": password}
    )
    assert response.status_code == 201
    result = response.json()
    assert result["id"] > 0
    assert result == {
        "id": result["id"],
        "email": "resident@example.com",
        "role": "resident",
    }
    user = database.get(User, result["id"])
    assert user is not None
    assert user.email == result["email"]
    assert user.role == Role.RESIDENT
    assert user.password_hash.startswith("$argon2id$")
    assert password_hash.verify(password, user.password_hash)


def test_duplicate_email_does_not_replace_password(
    api_client: TestClient, database: Session, password: str
) -> None:
    first = api_client.post(
        "/auth/register", json={"email": "resident@example.com", "password": password}
    )
    assert first.status_code == 201
    duplicate = api_client.post(
        "/auth/register",
        json={"email": "RESIDENT@example.com", "password": password + "new"},
    )
    assert duplicate.status_code == 409
    user = database.get(User, first.json()["id"])
    assert user is not None
    assert password_hash.verify(password, user.password_hash)


@pytest.mark.parametrize(
    ("email", "password", "extra", "field"),
    [
        ("bad-address", "example-length-password", {}, "body.email"),
        ("resident@example.com", "x" * 11, {}, "body.password"),
        ("resident@example.com", "x" * 129, {}, "body.password"),
        ("resident@example.com", "x" * 12, {"role": "duty"}, "body.role"),
    ],
)
def test_registration_rejects_invalid_data(
    api_client: TestClient,
    database: Session,
    email: str,
    password: str,
    extra: dict[str, str],
    field: str,
) -> None:
    response = api_client.post(
        "/auth/register", json={"email": email, "password": password, **extra}
    )
    assert response.status_code == 400
    assert any(item["field"] == field for item in response.json()["errors"])
    assert password not in response.text
    assert database.scalar(select(User.id).where(User.email == email)) is None


def test_internal_error_returned_to_client_is_sanitized(
    monkeypatch: pytest.MonkeyPatch, password: str
) -> None:
    def disconnected_db() -> None:
        raise RuntimeError("sample internal database details")

    monkeypatch.setitem(app.dependency_overrides, get_db, disconnected_db)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/auth/register",
            json={"email": "resident@example.com", "password": password},
        )
    assert response.status_code == 500
    assert response.json() == {"detail": "Внутренняя ошибка"}
