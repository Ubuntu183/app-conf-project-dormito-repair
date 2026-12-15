"""Проверка собранного Docker-образа через публичный HTTP API."""

import argparse
import asyncio
import json
import secrets
import statistics
import subprocess
from time import perf_counter
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def call_api(
    base_url: str,
    method: str,
    path: str,
    *,
    body: dict[str, str] | None = None,
    token: str | None = None,
) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(base_url + path, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=10) as response:
            content = response.read()
            return response.status, json.loads(content) if content else None
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


def sign_in(base_url: str, email: str, password: str) -> str:
    status, response = call_api(
        base_url, "POST", "/auth/login", body={"email": email, "password": password}
    )
    assert status == 200, "Вход завершился ошибкой"
    return response["access_token"]


def create_duty(project: str, email: str, password: str) -> None:
    result = subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            project,
            "exec",
            "-T",
            "app",
            "python",
            "-m",
            "dormito.create_duty",
            email,
        ],
        input=f"{password}\n{password}\n",
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, "Команда создания дежурного завершилась ошибкой"


async def read_ticket(host: str, port: int, path: str, token: str) -> float:
    started = perf_counter()
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(
            (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                f"Authorization: Bearer {token}\r\n"
                "Connection: close\r\n\r\n"
            ).encode()
        )
        await writer.drain()
        assert (await reader.readline()).split()[1] == b"200"
        await reader.read()
        return (perf_counter() - started) * 1000
    finally:
        writer.close()
        await writer.wait_closed()


async def benchmark(base_url: str, ticket_path: str, token: str) -> float:
    address = urlsplit(base_url)
    assert address.scheme == "http" and address.hostname and address.port
    timings = await asyncio.wait_for(
        asyncio.gather(
            *(
                read_ticket(
                    address.hostname,
                    address.port,
                    "/tickets" if index % 2 == 0 else ticket_path,
                    token,
                )
                for index in range(100)
            )
        ),
        timeout=20,
    )
    return statistics.quantiles(timings, n=100, method="inclusive")[94]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Адрес локального стека Compose")
    parser.add_argument("compose_project", help="Имя временного проекта Compose")
    args = parser.parse_args()
    base_url = args.base_url
    password = secrets.token_urlsafe(24)
    resident_email = "resident.smoke@example.com"
    duty_email = "duty.smoke@example.com"
    status, _ = call_api(
        base_url,
        "POST",
        "/auth/register",
        body={"email": resident_email, "password": password},
    )
    assert status == 201
    create_duty(args.compose_project, duty_email, password)
    resident = sign_in(base_url, resident_email, password)
    duty = sign_in(base_url, duty_email, password)

    details = {"location": "Комната 205", "description": "Не работает розетка"}
    status, ticket = call_api(
        base_url, "POST", "/tickets", body=details, token=resident
    )
    assert status == 201 and ticket["status"] == "open"
    ticket_path = f"/tickets/{ticket['id']}"
    status, _ = call_api(base_url, "PUT", ticket_path, body=details, token=resident)
    assert status == 200
    status, _ = call_api(
        base_url, "PUT", ticket_path, body={"status": "in_progress"}, token=resident
    )
    assert status == 403
    for state in ("in_progress", "closed"):
        status, changed = call_api(
            base_url, "PUT", ticket_path, body={"status": state}, token=duty
        )
        assert status == 200 and changed["status"] == state
    status, ticket = call_api(base_url, "GET", ticket_path, token=resident)
    assert status == 200 and ticket["status"] == "closed"

    status, disposable = call_api(
        base_url, "POST", "/tickets", body=details, token=resident
    )
    assert status == 201
    status, _ = call_api(
        base_url, "DELETE", f"/tickets/{disposable['id']}", token=resident
    )
    assert status == 204

    p95 = asyncio.run(benchmark(base_url, ticket_path, resident))
    print(
        f"100/100 HTTP 200, p95={p95:.1f} ms (50 ticket list and 50 ticket detail reads)"
    )
    status, _ = call_api(base_url, "POST", "/auth/logout", token=resident)
    assert status == 204
    status, _ = call_api(base_url, "GET", ticket_path, token=resident)
    assert status == 401
    print("MVP smoke: registration, both roles, ticket workflow and logout passed")


if __name__ == "__main__":
    main()
