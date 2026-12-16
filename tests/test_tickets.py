import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dormito.models import Ticket, TicketStatus, User

DETAILS = {"location": "Комната 205", "description": "Не работает розетка"}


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


def test_ticket_requires_authentication(
    api_client: TestClient, database: Session
) -> None:
    before = ticket_count(database)
    response = api_client.post("/tickets", json=DETAILS)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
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
