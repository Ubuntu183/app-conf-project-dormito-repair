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
        # Для отказов в доступе проверяем код ответа так же, как для успешных запросов.
        with error:
            return error.code, json.load(error)


def sign_in(base_url: str, email: str, password: str) -> str:
    status, response = call_api(
        base_url, "POST", "/auth/login", body={"email": email, "password": password}
    )
    assert status == 200, "Вход завершился ошибкой"
    return response["access_token"]


def create_duty(project: str, email: str, password: str) -> None:
    # Через публичную регистрацию можно создать только жильца.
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
        # Передаём пароль через stdin. Байты сохраняют LF и при запуске из Windows.
        input=f"{password}\n{password}\n".encode(),
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, "Команда создания дежурного завершилась ошибкой"


async def read_ticket(host: str, port: int, path: str, token: str) -> float:
    # В задержку входят соединение и чтение всего ответа, включая тело.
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
        status_line = await reader.readline()
        assert status_line.startswith(b"HTTP/1.1 200 "), (path, status_line)
        await reader.read()
        return (perf_counter() - started) * 1000
    finally:
        writer.close()
        await writer.wait_closed()


async def benchmark(base_url: str, ticket_path: str, token: str) -> float:
    address = urlsplit(base_url)
    assert address.scheme == "http" and address.hostname and address.port
    # Все запросы запускаются вместе. Чередование даёт по 50 чтений каждого вида.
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
    # Границы процентилей начинаются с 1%, поэтому p95 имеет индекс 94.
    return statistics.quantiles(timings, n=100, method="inclusive")[94]


def register_resident(base_url: str, email: str) -> str:
    password = secrets.token_urlsafe(24)
    status, _ = call_api(
        base_url, "POST", "/auth/register", body={"email": email, "password": password}
    )
    assert status == 201
    return sign_in(base_url, email, password)


def check_workflow(base_url: str, resident: str, other: str, duty: str) -> str:
    details = {"location": "Комната 205", "description": "Не работает розетка"}
    status, ticket = call_api(
        base_url, "POST", "/tickets", body=details, token=resident
    )
    assert status == 201 and ticket["status"] == "open"
    ticket_path = f"/tickets/{ticket['id']}"

    # Чужую заявку нельзя обнаружить ни по номеру, ни в списке.
    status, _ = call_api(base_url, "GET", ticket_path, token=other)
    assert status == 404
    status, page = call_api(base_url, "GET", "/tickets", token=other)
    assert status == 200 and page["total"] == 0

    corrected = {**details, "location": "Комната 206"}
    status, edited = call_api(
        base_url, "PUT", ticket_path, body=corrected, token=resident
    )
    assert status == 200 and edited["location"] == corrected["location"]
    status, _ = call_api(
        base_url, "PUT", ticket_path, body={"status": "in_progress"}, token=resident
    )
    assert status == 403

    # Дежурный меняет статус, а результат сверяем также в сеансе автора.
    status, _ = call_api(
        base_url, "PUT", ticket_path, body={"status": "closed"}, token=duty
    )
    assert status == 409
    for state in ("in_progress", "closed"):
        status, changed = call_api(
            base_url, "PUT", ticket_path, body={"status": state}, token=duty
        )
        assert status == 200 and changed["status"] == state
        status, current = call_api(base_url, "GET", ticket_path, token=resident)
        assert status == 200 and current == changed
    status, _ = call_api(base_url, "DELETE", ticket_path, token=resident)
    assert status == 409

    # Для удаления нужна открытая заявка. Закрытая останется для замера чтения.
    status, disposable = call_api(
        base_url, "POST", "/tickets", body=details, token=other
    )
    assert status == 201
    status, queue = call_api(base_url, "GET", "/tickets?status=open", token=duty)
    assert status == 200 and queue["items"] == [disposable]
    status, closed = call_api(base_url, "GET", "/tickets?status=closed", token=duty)
    assert status == 200 and closed["items"] == [changed]
    status, second_page = call_api(
        base_url, "GET", "/tickets?page=2&page_size=1", token=duty
    )
    assert status == 200 and second_page == {
        "items": [disposable],
        "page": 2,
        "page_size": 1,
        "total": 2,
    }
    disposable_path = f"/tickets/{disposable['id']}"
    status, _ = call_api(base_url, "DELETE", disposable_path, token=other)
    assert status == 204
    status, _ = call_api(base_url, "GET", disposable_path, token=other)
    assert status == 404
    return ticket_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Адрес локального стека Compose")
    parser.add_argument("compose_project", help="Имя временного проекта Compose")
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")

    # Проверяем файлы именно из образа, который запущен через Compose.
    for path in ("/ui/", "/ui/styles.css", "/ui/app.js", "/ui/duty.js"):
        with urlopen(base_url + path, timeout=10) as response:
            assert response.status == 200 and response.read(), path
    print("UI smoke: page, stylesheet and script served from the image")

    # Фиксированные адреса и пустая очередь требуют отдельной чистой базы.
    resident = register_resident(base_url, "resident.smoke@example.com")
    other = register_resident(base_url, "other.smoke@example.com")
    duty_email = "duty.smoke@example.com"
    password = secrets.token_urlsafe(24)
    create_duty(args.compose_project, duty_email, password)
    duty = sign_in(base_url, duty_email, password)
    ticket_path = check_workflow(base_url, resident, other, duty)

    # Ошибки HTTP останавливают проверку. Задержку сравниваем с целью ТЗ отдельно.
    p95 = asyncio.run(benchmark(base_url, ticket_path, resident))
    print(
        f"100/100 HTTP 200, p95={p95:.1f} ms (50 ticket list and 50 ticket detail reads)"
    )
    for token in (resident, other, duty):
        status, _ = call_api(base_url, "POST", "/auth/logout", token=token)
        assert status == 204
        status, _ = call_api(base_url, "GET", "/tickets", token=token)
        assert status == 401
    print("MVP smoke: registration, both roles, ticket workflow and logout passed")


if __name__ == "__main__":
    main()
