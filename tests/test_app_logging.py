import json
import re
from io import StringIO
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app_logging import RequestLoggingMiddleware, app_logger
from main import app
from settings import settings


@pytest.fixture
def app_log(monkeypatch: pytest.MonkeyPatch) -> StringIO:
    stream = StringIO()
    monkeypatch.setattr(app_logger.handlers[0], "stream", stream)
    return stream


def records(log: StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in log.getvalue().splitlines()]


def test_database_warning_has_same_request_id_as_response(
    app_log: StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        settings, "database_url", SecretStr("postgresql://127.0.0.1:1/app")
    )
    with TestClient(app) as client:
        response = client.get(
            "/health?private=hidden-query", headers={"X-Request-ID": "health-1"}
        )

    assert response.status_code == 503
    assert response.headers["X-Request-ID"] == "health-1"
    warning, request = records(app_log)
    assert warning["level"] == "warning"
    assert warning["event"] == "database unavailable"
    assert request["level"] == "error"
    assert request["status_code"] == 503
    for line in (warning, request):
        assert line["request_id"] == "health-1"
        assert line["method"] == "GET"
        assert line["path"] == "/health"
        assert line["timestamp"].endswith("Z")
    assert "hidden-query" not in app_log.getvalue()


def test_invalid_request_id_is_replaced_without_reusing_context(
    app_log: StringIO,
) -> None:
    with TestClient(app) as client:
        first = client.get("/version", headers={"X-Request-ID": "bad id"})
        second = client.get("/version")

    first_id = first.headers["X-Request-ID"]
    second_id = second.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", first_id)
    assert re.fullmatch(r"[0-9a-f]{32}", second_id)
    assert first_id != second_id
    assert [line["request_id"] for line in records(app_log)] == [first_id, second_id]
    assert "bad id" not in app_log.getvalue()


def test_failed_handler_returns_request_id_without_exception_message(
    app_log: StringIO,
) -> None:
    isolated_app = FastAPI()
    isolated_app.add_middleware(RequestLoggingMiddleware)

    @isolated_app.get("/crash")
    def crash() -> None:
        raise RuntimeError("private runtime detail")

    with TestClient(isolated_app) as client:
        response = client.get("/crash", headers={"X-Request-ID": "crash-1"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Внутренняя ошибка"}
    assert response.headers["X-Request-ID"] == "crash-1"
    (request,) = records(app_log)
    assert request["request_id"] == "crash-1"
    assert request["error_type"] == "RuntimeError"
    assert "private runtime detail" not in app_log.getvalue()


def test_authenticated_request_logs_account_id_without_credentials(
    app_log: StringIO, api_client: TestClient, resident: dict[str, str]
) -> None:
    response = api_client.get(
        "/tickets", headers={**resident, "X-Request-ID": "resident-1"}
    )
    assert response.status_code == 200
    registration = next(
        line for line in records(app_log) if line["path"] == "/auth/register"
    )
    request = records(app_log)[-1]
    assert request["request_id"] == "resident-1"
    assert request["level"] == "info"
    assert isinstance(request["user_id"], int)
    assert request["user_id"] == registration["user_id"]
    assert resident["Authorization"].split()[1] not in app_log.getvalue()
    assert "resident@example.com" not in app_log.getvalue()
