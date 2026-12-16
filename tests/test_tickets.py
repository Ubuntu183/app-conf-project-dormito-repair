from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dormito.auth import AuthenticatedSession
from dormito.models import Role, Ticket, TicketStatus, User
from dormito.tickets import get_ticket, list_tickets

DETAILS = {"location": "Комната 205", "description": "Не работает розетка"}


def submit(
    client: TestClient, headers: dict[str, str], **changes: str
) -> dict[str, Any]:
    response = client.post("/tickets", json={**DETAILS, **changes}, headers=headers)
    assert response.status_code == 201, response.json()
    return response.json()


def ticket_count(database: Session) -> int:
    return database.scalars(select(func.count()).select_from(Ticket)).one()


def test_resident_creates_open_ticket(
    api_client: TestClient, database: Session, resident: dict[str, str]
) -> None:
    response = api_client.post(
        "/tickets",
        headers=resident,
        json={"location": " Комната 205 ", "description": "\tНе работает розетка\n"},
    )
    assert response.status_code == 201
    result = response.json()
    author_id = database.scalars(
        select(User.id).where(User.email == "resident@example.com")
    ).one()
    assert result["id"] > 0
    assert result == {
        "id": result["id"],
        "author_id": author_id,
        **DETAILS,
        "status": "open",
    }
    ticket = database.get(Ticket, result["id"])
    assert ticket is not None
    assert ticket.author_id == author_id
    assert ticket.location == DETAILS["location"]
    assert ticket.description == DETAILS["description"]
    assert ticket.status == TicketStatus.OPEN


def test_ticket_accepts_maximum_field_lengths(
    api_client: TestClient, resident: dict[str, str]
) -> None:
    details = {"location": "а" * 200, "description": "б" * 2000}
    response = api_client.post("/tickets", headers=resident, json=details)
    assert response.status_code == 201
    assert response.json()["location"] == details["location"]
    assert response.json()["description"] == details["description"]


@pytest.mark.parametrize(
    ("details", "field"),
    [
        ({"description": "Течёт кран"}, "location"),
        ({"location": "Кухня"}, "description"),
        ({**DETAILS, "location": " \t "}, "location"),
        ({**DETAILS, "description": "\n "}, "description"),
        ({**DETAILS, "location": "а" * 201}, "location"),
        ({**DETAILS, "description": "б" * 2001}, "description"),
        ({**DETAILS, "author_id": 123}, "author_id"),
        ({**DETAILS, "status": "closed"}, "status"),
    ],
)
def test_invalid_ticket_is_not_saved(
    api_client: TestClient,
    database: Session,
    resident: dict[str, str],
    details: dict[str, str | int],
    field: str,
) -> None:
    before = ticket_count(database)
    response = api_client.post("/tickets", headers=resident, json=details)
    assert response.status_code == 400
    assert [error["field"] for error in response.json()["errors"]] == [f"body.{field}"]
    assert ticket_count(database) == before


def test_logged_out_resident_cannot_submit_ticket(
    api_client: TestClient, database: Session, resident: dict[str, str]
) -> None:
    assert api_client.post("/auth/logout", headers=resident).status_code == 204
    before = ticket_count(database)
    response = api_client.post("/tickets", headers=resident, json=DETAILS)
    assert response.status_code == 401
    assert ticket_count(database) == before


def test_duty_cannot_submit_ticket(
    api_client: TestClient, database: Session, duty: dict[str, str]
) -> None:
    before = ticket_count(database)
    response = api_client.post("/tickets", headers=duty, json=DETAILS)
    assert response.status_code == 403
    assert ticket_count(database) == before


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/tickets", None),
        ("POST", "/tickets", DETAILS),
        ("GET", "/tickets/1", None),
        ("PUT", "/tickets/1", DETAILS),
        ("DELETE", "/tickets/1", None),
    ],
)
def test_ticket_endpoints_require_authentication(
    api_client: TestClient,
    database: Session,
    method: str,
    path: str,
    body: dict[str, str] | None,
) -> None:
    before = ticket_count(database)
    response = api_client.request(method, path, json=body)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert ticket_count(database) == before


def test_ticket_visibility_depends_on_role(
    api_client: TestClient,
    resident: dict[str, str],
    other_resident: dict[str, str],
    duty: dict[str, str],
) -> None:
    first = submit(api_client, resident)
    second = submit(api_client, other_resident, location="Кухня")
    path = f"/tickets/{first['id']}"

    assert api_client.get(path, headers=resident).json() == first
    assert api_client.get(path, headers=duty).json() == first
    hidden = api_client.get(path, headers=other_resident)
    assert hidden.status_code == 404
    assert hidden.json() == {"detail": "Заявка не найдена"}
    assert api_client.put(path, json=DETAILS, headers=other_resident).status_code == 404
    assert api_client.delete(path, headers=other_resident).status_code == 404
    own = api_client.get("/tickets", headers=other_resident).json()
    assert own["items"] == [second]
    assert own["total"] == 1
    assert api_client.get("/tickets", headers=duty).json()["items"] == [first, second]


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


def test_status_filter_applies_to_items_and_total(
    api_client: TestClient, database: Session, resident: dict[str, str]
) -> None:
    ticket = submit(api_client, resident)
    database.add(
        Ticket(
            author_id=ticket["author_id"],
            location="Кухня",
            description="Протекает кран",
            status=TicketStatus.IN_PROGRESS,
        )
    )
    database.commit()

    path = "/tickets?status=open&page_size=100"
    page = api_client.get(path, headers=resident).json()
    assert page == {"items": [ticket], "page": 1, "page_size": 100, "total": 1}
    empty = api_client.get(f"{path}&page=2", headers=resident).json()
    assert empty["items"] == []
    assert empty["total"] == 1
    closed = api_client.get("/tickets?status=closed", headers=resident).json()
    assert closed["items"] == []
    assert closed["total"] == 0


@pytest.mark.parametrize(
    "path",
    [
        "/tickets?page=0",
        "/tickets?page=1000001",
        "/tickets?page_size=0",
        "/tickets?page_size=101",
        "/tickets?status=unknown",
        "/tickets/0",
        "/tickets/2147483648",
    ],
)
def test_invalid_ticket_query_returns_bad_request(
    api_client: TestClient, resident: dict[str, str], path: str
) -> None:
    response = api_client.get(path, headers=resident)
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
    assert api_client.get("/tickets", headers=duty).json()["items"] == [response.json()]
    assert api_client.get("/tickets", headers=resident).json()["total"] == 0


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
    assert api_client.get(path, headers=resident).json() == response.json()
    deleted = api_client.delete(path, headers=resident)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert api_client.get(path, headers=resident).status_code == 404
    assert api_client.delete(path, headers=resident).status_code == 404
    assert api_client.put(path, headers=resident, json=updated).status_code == 404


def test_duty_cannot_edit_or_delete_ticket(
    api_client: TestClient, resident: dict[str, str], duty: dict[str, str]
) -> None:
    ticket = submit(api_client, resident)
    path = f"/tickets/{ticket['id']}"
    assert api_client.put(path, headers=duty, json=DETAILS).status_code == 403
    assert api_client.delete(path, headers=duty).status_code == 403
    assert api_client.get(path, headers=resident).json() == ticket


def advance_ticket(
    client: TestClient, path: str, duty: dict[str, str], target: TicketStatus
) -> None:
    for status in (TicketStatus.IN_PROGRESS, TicketStatus.CLOSED):
        response = client.put(path, headers=duty, json={"status": status})
        assert response.status_code == 200
        if status == target:
            return
    pytest.fail(f"Недопустимый целевой статус {target}")


@pytest.mark.parametrize("status", [TicketStatus.IN_PROGRESS, TicketStatus.CLOSED])
def test_resident_cannot_change_ticket_after_work_starts(
    api_client: TestClient,
    resident: dict[str, str],
    duty: dict[str, str],
    status: TicketStatus,
) -> None:
    ticket = submit(api_client, resident)
    path = f"/tickets/{ticket['id']}"
    advance_ticket(api_client, path, duty, status)

    update = {**DETAILS, "description": "Не работает свет"}
    assert api_client.put(path, headers=resident, json=update).status_code == 409
    assert api_client.delete(path, headers=resident).status_code == 409
    assert api_client.get(path, headers=resident).json() == {**ticket, "status": status}


@pytest.mark.parametrize(
    "changes",
    [
        {"location": "Кухня"},
        {**DETAILS, "description": "  "},
        {**DETAILS, "author_id": 77},
        {**DETAILS, "status": "closed"},
    ],
)
def test_invalid_edit_leaves_ticket_unchanged(
    api_client: TestClient, resident: dict[str, str], changes: dict[str, str | int]
) -> None:
    ticket = submit(api_client, resident)
    path = f"/tickets/{ticket['id']}"
    assert api_client.put(path, headers=resident, json=changes).status_code == 400
    assert api_client.get(path, headers=resident).json() == ticket


def test_duty_processes_queue_and_resident_tracks_status(
    api_client: TestClient,
    resident: dict[str, str],
    other_resident: dict[str, str],
    duty: dict[str, str],
) -> None:
    ticket = submit(api_client, resident)
    another = submit(api_client, other_resident, description="Не закрывается окно")
    path = f"/tickets/{ticket['id']}"
    assert api_client.get("/tickets", headers=duty).json()["items"] == [ticket, another]

    forbidden = api_client.put(path, json={"status": "in_progress"}, headers=resident)
    assert forbidden.status_code == 403
    skipped = api_client.put(path, json={"status": "closed"}, headers=duty)
    assert skipped.status_code == 409
    assert api_client.get(path, headers=resident).json() == ticket

    for status in ("open", "in_progress", "closed"):
        expected = {**ticket, "status": status}
        for _ in range(2):
            response = api_client.put(path, json={"status": status}, headers=duty)
            assert response.status_code == 200
            assert response.json() == expected
        assert api_client.get(path, headers=resident).json() == expected
        assert api_client.get(path, headers=other_resident).status_code == 404

    queue = api_client.get("/tickets?status=open", headers=duty).json()
    assert queue["items"] == [another]
    assert queue["total"] == 1
    closed = api_client.get("/tickets?status=closed", headers=other_resident).json()
    assert closed["total"] == 0


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (TicketStatus.IN_PROGRESS, TicketStatus.OPEN),
        (TicketStatus.CLOSED, TicketStatus.IN_PROGRESS),
        (TicketStatus.CLOSED, TicketStatus.OPEN),
    ],
)
def test_duty_cannot_reverse_status(
    api_client: TestClient,
    resident: dict[str, str],
    duty: dict[str, str],
    current: TicketStatus,
    requested: TicketStatus,
) -> None:
    ticket = submit(api_client, resident)
    path = f"/tickets/{ticket['id']}"
    advance_ticket(api_client, path, duty, current)

    denied = api_client.put(path, headers=duty, json={"status": requested})
    assert denied.status_code == 409
    assert api_client.get(path, headers=resident).json()["status"] == current


def test_duty_must_send_only_a_valid_status(
    api_client: TestClient, resident: dict[str, str], duty: dict[str, str]
) -> None:
    ticket = submit(api_client, resident)
    path = f"/tickets/{ticket['id']}"
    for data in ({"status": "unknown"}, {**DETAILS, "status": "in_progress"}):
        response = api_client.put(path, headers=duty, json=data)
        assert response.status_code == 400
        assert response.json()["errors"]
    assert api_client.get(path, headers=resident).json() == ticket
