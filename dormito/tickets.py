from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Select, func, select

from .auth import AuthenticatedSession, CurrentSession
from .database import Database
from .errors import COMMON_RESPONSES
from .models import Role, Ticket, TicketStatus

router = APIRouter(
    prefix="/tickets",
    tags=["Заявки на ремонт"],
    responses={
        **COMMON_RESPONSES,
        401: {"description": "Требуется действующий токен доступа"},
    },
)

TicketId = Annotated[int, Path(ge=1, le=2_147_483_647)]


class TicketDetails(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: Annotated[
        str, Field(min_length=1, max_length=200, examples=["Комната 205"])
    ]
    description: Annotated[
        str,
        Field(min_length=1, max_length=2000, examples=["Не работает розетка"]),
    ]


class TicketView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # У заявок из первой ревизии базы не было автора и места.
    author_id: int | None
    location: str | None
    description: str
    status: TicketStatus


class TicketPage(BaseModel):
    items: list[TicketView]
    page: int
    page_size: int
    total: int


def visible_tickets(user: AuthenticatedSession) -> Select[Ticket]:
    statement = select(Ticket)
    if user.role == Role.RESIDENT:
        statement = statement.where(Ticket.author_id == user.user_id)
    return statement


def find_ticket(db: Database, user: AuthenticatedSession, ticket_id: int) -> Ticket:
    statement = visible_tickets(user).where(Ticket.id == ticket_id)
    ticket = db.scalar(statement)
    if ticket is None:
        raise HTTPException(404, "Заявка не найдена")
    return ticket


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Создать заявку",
    responses={403: {"description": "Создавать заявки может жилец"}},
)
def create_ticket(
    data: TicketDetails, user: CurrentSession, db: Database
) -> TicketView:
    if user.role != Role.RESIDENT:
        raise HTTPException(403, "Создавать заявки может жилец")
    ticket = Ticket(
        author_id=user.user_id,
        location=data.location,
        description=data.description,
    )
    db.add(ticket)
    db.commit()
    return TicketView.model_validate(ticket)


@router.get("", summary="Получить список заявок")
def list_tickets(
    user: CurrentSession,
    db: Database,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    state: Annotated[TicketStatus | None, Query(alias="status")] = None,
) -> TicketPage:
    statement = visible_tickets(user)
    if state is not None:
        statement = statement.where(Ticket.status == state)
    # Завершаем чтение до того, как FastAPI отправит ответ в другой поток.
    with db.begin():
        rows = db.execute(
            statement.add_columns(func.count().over())
            .order_by(Ticket.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        if rows:
            total = rows[0][1]
        elif page > 1:
            # За пределами списка страница пуста, но общий размер сохраняется.
            total = db.scalar(statement.with_only_columns(func.count(Ticket.id))) or 0
        else:
            total = 0
        return TicketPage(
            items=[TicketView.model_validate(ticket) for ticket, _ in rows],
            page=page,
            page_size=page_size,
            total=total,
        )


@router.get(
    "/{ticket_id}",
    summary="Получить заявку по номеру",
    responses={404: {"description": "Заявка не найдена"}},
)
def get_ticket(ticket_id: TicketId, user: CurrentSession, db: Database) -> TicketView:
    with db.begin():
        return TicketView.model_validate(find_ticket(db, user, ticket_id))
