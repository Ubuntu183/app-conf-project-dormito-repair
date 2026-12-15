from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dormito.auth import AuthenticatedSession
from dormito.models import Role, Ticket
from dormito.tickets import get_ticket, list_tickets

REQUEST = {"location": "Комната 205", "description": "Не работает розетка"}


def submit(
    client: TestClient, headers: dict[str, str], **changes: str
) -> dict[str, Any]:
    response = client.post("/tickets", json={**REQUEST, **changes}, headers=headers)
    assert response.status_code == 201, response.json()
    return response.json()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/tickets", None),
        ("POST", "/tickets", REQUEST),
        ("GET", "/tickets/1", None),
        ("PUT", "/tickets/1", REQUEST),
        ("DELETE", "/tickets/1", None),
    ],
)
def test_ticket_endpoints_require_authentication(
    api_client: TestClient, method: str, path: str, body: dict[str, str] | None
) -> None:
    response = api_client.request(method, path, json=body)
    assert response.status_code == 401


def test_resident_creates_reads_edits_and_removes_own_ticket(
    api_client: TestClient, resident: dict[str, str]
) -> None:
    ticket = submit(api_client, resident, location=" Комната 205 ")
    assert ticket["location"] == "Комната 205"
    assert ticket["status"] == "open"
    assert isinstance(ticket["author_id"], int)
    path = f"/tickets/{ticket['id']}"
    assert api_client.get(path, headers=resident).json() == ticket

    updated = {"location": "Комната 206", "description": "Сломан светильник"}
    response = api_client.put(path, json=updated, headers=resident)
    assert response.status_code == 200
    assert response.json() == {**ticket, **updated}
    assert api_client.delete(path, headers=resident).status_code == 204
    assert api_client.get(path, headers=resident).status_code == 404


def test_residents_cannot_access_each_others_tickets(
    api_client: TestClient, resident: dict[str, str], other_resident: dict[str, str]
) -> None:
    ticket = submit(api_client, resident)
    other_ticket = submit(api_client, other_resident)
    path = f"/tickets/{ticket['id']}"

    assert api_client.get(path, headers=other_resident).status_code == 404
    assert api_client.put(path, json=REQUEST, headers=other_resident).status_code == 404
    assert api_client.delete(path, headers=other_resident).status_code == 404
    assert api_client.get("/tickets", headers=other_resident).json()["items"] == [
        other_ticket
    ]


def test_ticket_reads_finish_their_transactions(
    api_client: TestClient, database: Session, resident: dict[str, str]
) -> None:
    record = submit(api_client, resident)
    actor = AuthenticatedSession(
        token_digest="", user_id=record["author_id"], role=Role.RESIDENT
    )

    assert list_tickets(actor, database).total == 1
    assert not database.in_transaction()
    assert get_ticket(record["id"], actor, database).id == record["id"]
    assert not database.in_transaction()


def test_duty_processes_queue_and_resident_tracks_status(
    api_client: TestClient,
    resident: dict[str, str],
    other_resident: dict[str, str],
    duty: dict[str, str],
) -> None:
    ticket = submit(api_client, resident)
    another = submit(api_client, other_resident, description="Не закрывается окно")
    queue = api_client.get("/tickets", headers=duty).json()
    assert queue["items"] == [ticket, another]
    path = f"/tickets/{ticket['id']}"

    assert api_client.post("/tickets", json=REQUEST, headers=duty).status_code == 403
    assert api_client.delete(path, headers=duty).status_code == 403
    assert api_client.put(path, json=REQUEST, headers=duty).status_code == 403
    assert (
        api_client.put(
            path, json={"status": "in_progress"}, headers=resident
        ).status_code
        == 403
    )
    assert (
        api_client.put(path, json={"status": "closed"}, headers=duty).status_code == 409
    )

    for _ in range(2):
        response = api_client.put(path, json={"status": "in_progress"}, headers=duty)
        assert response.status_code == 200
        assert response.json()["status"] == "in_progress"
    assert api_client.put(path, json=REQUEST, headers=resident).status_code == 409
    assert api_client.delete(path, headers=resident).status_code == 409

    response = api_client.put(path, json={"status": "closed"}, headers=duty)
    assert response.status_code == 200
    assert api_client.get(path, headers=resident).json()["status"] == "closed"
    assert api_client.get("/tickets", params={"status": "open"}, headers=duty).json()[
        "items"
    ] == [another]


def test_ticket_list_uses_stable_pagination_and_total(
    api_client: TestClient, resident: dict[str, str], other_resident: dict[str, str]
) -> None:
    first = submit(api_client, resident)
    second = submit(api_client, resident)
    submit(api_client, other_resident)

    default_page = api_client.get("/tickets", headers=resident).json()
    assert default_page == {
        "items": [first, second],
        "page": 1,
        "page_size": 20,
        "total": 2,
    }
    second_page = api_client.get(
        "/tickets", headers=resident, params={"page": 2, "page_size": 1}
    ).json()
    assert second_page == {"items": [second], "page": 2, "page_size": 1, "total": 2}
    empty_page = api_client.get("/tickets", headers=resident, params={"page": 3}).json()
    assert empty_page["items"] == []
    assert empty_page["total"] == 2


@pytest.mark.parametrize(
    ("method", "path", "data"),
    [
        ("POST", "/tickets", {"location": "  ", "description": "Не работает розетка"}),
        ("POST", "/tickets", {**REQUEST, "author_id": 123}),
        ("GET", "/tickets?page=0", None),
        ("GET", "/tickets?page_size=101", None),
        ("GET", "/tickets?status=unknown", None),
        ("GET", "/tickets/0", None),
    ],
)
def test_ticket_validation(
    api_client: TestClient,
    resident: dict[str, str],
    method: str,
    path: str,
    data: dict[str, Any] | None,
) -> None:
    response = api_client.request(method, path, json=data, headers=resident)
    assert response.status_code == 400
    assert response.json()["errors"]


def test_old_ticket_without_author_is_visible_to_duty(
    api_client: TestClient,
    database: Session,
    resident: dict[str, str],
    duty: dict[str, str],
) -> None:
    ticket = Ticket(description="Заявка из первой версии базы")
    database.add(ticket)
    database.commit()
    path = f"/tickets/{ticket.id}"
    assert api_client.get(path, headers=resident).status_code == 404
    response = api_client.get(path, headers=duty)
    assert response.status_code == 200
    assert response.json() == {
        "id": ticket.id,
        "author_id": None,
        "location": None,
        "description": ticket.description,
        "status": "open",
    }
