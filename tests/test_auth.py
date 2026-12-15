import sys
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from dormito import create_duty
from dormito.auth import require_session
from dormito.database import get_db
from dormito.models import AccessSession, Role, User
from dormito.security import token_digest, verify_password
from main import app


def test_registration_normalizes_email_and_hashes_password(
    api_client: TestClient, database: Session, password: str
) -> None:
    response = api_client.post(
        "/auth/register", json={"email": "Resident@EXAMPLE.com", "password": password}
    )
    assert response.status_code == 201
    result = response.json()
    assert result == {
        "id": result["id"],
        "email": "resident@example.com",
        "role": "resident",
    }
    user = database.get(User, result["id"])
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(password, user.password_hash)
    assert not verify_password(password + "wrong", user.password_hash)

    duplicate = api_client.post(
        "/auth/register", json={"email": "RESIDENT@example.com", "password": password}
    )
    assert duplicate.status_code == 409


@pytest.mark.parametrize(
    ("email", "password", "extra", "field"),
    [
        ("bad-address", "example-length-password", {}, "body.email"),
        ("resident@example.com", "short", {}, "body.password"),
        (
            "resident@example.com",
            "example-length-password",
            {"role": "duty"},
            "body.role",
        ),
    ],
)
def test_registration_rejects_invalid_data(
    api_client: TestClient, email: str, password: str, extra: dict[str, str], field: str
) -> None:
    response = api_client.post(
        "/auth/register", json={"email": email, "password": password, **extra}
    )
    assert response.status_code == 400
    assert any(item["field"] == field for item in response.json()["errors"])
    assert password not in response.text


def test_login_errors_do_not_disclose_account_existence(
    api_client: TestClient, resident: dict[str, str], password: str
) -> None:
    responses = [
        api_client.post(
            "/auth/login", json={"email": email, "password": password + "wrong"}
        )
        for email in ("resident@example.com", "unregistered@example.com")
    ]
    assert responses[0].json() == responses[1].json()
    for response in responses:
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_login_stores_session_digest_and_expiry(
    api_client: TestClient, database: Session, resident: dict[str, str], password: str
) -> None:
    response = api_client.post(
        "/auth/login", json={"email": "resident@example.com", "password": password}
    )
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    token = response.json()["access_token"]
    assert response.json()["expires_in"] == 3600
    assert response.json()["token_type"] == "bearer"
    assert database.get(AccessSession, token) is None
    access_session = database.get(AccessSession, token_digest(token))
    assert access_session is not None
    assert access_session.expires_at > datetime.now(UTC)


def test_expired_session_cannot_access_an_endpoint(
    api_client: TestClient, database: Session, resident: dict[str, str]
) -> None:
    token = resident["Authorization"].removeprefix("Bearer ")
    database.execute(
        update(AccessSession)
        .where(AccessSession.token_digest == token_digest(token))
        .values(expires_at=datetime.now(UTC) - timedelta(minutes=5))
    )
    database.commit()
    assert api_client.get("/tickets", headers=resident).status_code == 401


def test_authentication_finishes_its_transaction(
    database: Session, resident: dict[str, str]
) -> None:
    token = resident["Authorization"].removeprefix("Bearer ")
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    require_session(credentials, database)
    assert not database.in_transaction()


def test_logout_revokes_only_the_current_session(
    api_client: TestClient,
    resident: dict[str, str],
    login_headers: Callable[[str], dict[str, str]],
) -> None:
    second_session = login_headers("resident@example.com")
    assert api_client.post("/auth/logout", headers=resident).status_code == 204
    assert api_client.get("/tickets", headers=resident).status_code == 401
    assert api_client.get("/tickets", headers=second_session).status_code == 200


def test_duty_account_can_be_provisioned_and_sign_in(
    api_client: TestClient,
    database: Session,
    password: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = "duty.cli@example.com"
    monkeypatch.setattr(sys, "argv", ["create_duty", email])
    monkeypatch.setattr(create_duty, "getpass", lambda _: password)
    monkeypatch.setattr(create_duty, "session_factory", lambda: nullcontext(database))
    create_duty.main()

    user = database.scalar(select(User).where(User.email == email))
    assert user is not None
    assert user.role == Role.DUTY
    assert (
        api_client.post(
            "/auth/login", json={"email": email, "password": password}
        ).status_code
        == 200
    )


def test_internal_error_returned_to_client_is_sanitized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    internal_details = "sample internal database details"

    def disconnected_db() -> None:
        raise RuntimeError(internal_details)

    monkeypatch.setitem(app.dependency_overrides, get_db, disconnected_db)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/auth/register",
            json={
                "email": "resident@example.com",
                "password": "example-length-password",
            },
        )
    assert response.status_code == 500
    assert response.json() == {"detail": "Внутренняя ошибка"}
