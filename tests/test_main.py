import os
import runpy
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from pydantic import SecretStr

from main import app
from settings import settings

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UNREACHABLE_DATABASE_URL = "postgresql://127.0.0.1:1/postgres"


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def test_root(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Hello World"}


def test_version(client: TestClient) -> None:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as metadata:
        version = tomllib.load(metadata)["project"]["version"]
    response = client.get("/version")
    assert response.status_code == 200
    assert response.json() == {"version": version, "team": "dormito-repair"}


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "ok"}


def test_health_database_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "database_url", SecretStr(UNREACHABLE_DATABASE_URL))
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unhealthy", "database": "unavailable"}


def test_migrations_applied() -> None:
    migrations = ScriptDirectory.from_config(Config(PROJECT_ROOT / "alembic.ini"))
    with psycopg.connect(
        settings.database_url.get_secret_value(),
        connect_timeout=settings.db_connect_timeout,
    ) as connection:
        revisions = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall()
        connection.execute("SELECT id, description FROM tickets LIMIT 0")
    assert revisions == [(migrations.get_current_head(),)]


@pytest.mark.parametrize("mode", ["dev", "prod"])
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_documentation(
    monkeypatch: pytest.MonkeyPatch, mode: str, path: str
) -> None:
    monkeypatch.setattr(settings, "app_env", mode)
    isolated_app = runpy.run_module("main")["app"]
    with TestClient(isolated_app) as client:
        response = client.get(path)
    if mode == "prod":
        assert response.status_code == 404
    else:
        assert response.status_code == 200
        if path == "/openapi.json":
            paths = response.json()["paths"]
            assert {"/", "/health", "/version", "/auth/me"} <= paths.keys()
            assert all(not path.startswith("/ui") for path in paths)
        else:
            name = "Swagger UI" if path == "/docs" else "ReDoc"
            assert name in response.text


@pytest.mark.parametrize("mode", ["dev", "prod"])
def test_browser_interface_serves_assets(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setattr(settings, "app_env", mode)
    isolated_app = runpy.run_module("main")["app"]
    with TestClient(isolated_app) as client:
        response = client.get("/ui", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["Location"].endswith("/ui/")
        for path, media_type in (
            ("/ui/", "text/html"),
            ("/ui/styles.css", "text/css"),
            ("/ui/app.js", "javascript"),
            ("/ui/duty.js", "javascript"),
        ):
            response = client.get(path)
            assert response.status_code == 200
            assert media_type in response.headers["Content-Type"]
            assert response.content


@pytest.mark.parametrize(
    ("variable", "value", "expected"),
    [
        ("DATABASE_URL", None, "DATABASE_URL: Field required"),
        ("APP_ENV", "stage", "APP_ENV: Input should be 'dev' or 'prod'"),
        (
            "DATABASE_URL",
            "invalid-connection-string",
            "DATABASE_URL: Value error, ожидается строка подключения PostgreSQL",
        ),
        (
            "DB_CONNECT_TIMEOUT",
            "0",
            "DB_CONNECT_TIMEOUT: Input should be greater than or equal to 1",
        ),
        ("LOG_LEVEL", "TRACE", "LOG_LEVEL: Input should be"),
    ],
    ids=[
        "missing-dsn",
        "invalid-mode",
        "invalid-dsn",
        "invalid-timeout",
        "invalid-log-level",
    ],
)
def test_import_rejects_invalid_settings(
    tmp_path: Path, variable: str, value: str | None, expected: str
) -> None:
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper()
        not in {"APP_ENV", "DATABASE_URL", "DB_CONNECT_TIMEOUT", "LOG_LEVEL"}
    }
    env.update(
        PYTHONPATH=str(PROJECT_ROOT),
        PYTHONIOENCODING="utf-8",
        APP_ENV="dev",
        DATABASE_URL=UNREACHABLE_DATABASE_URL,
    )
    if value is None:
        env.pop(variable)
    else:
        env[variable] = value
    result = subprocess.run(
        [sys.executable, "-c", "import main"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert result.returncode == 1
    assert "Ошибка конфигурации DormitoRepair" in result.stderr
    assert expected in result.stderr
    if value is not None and variable == "DATABASE_URL":
        assert value not in result.stderr
