from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response, status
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

TicketId = Annotated[
    int, Path(ge=1, le=2_147_483_647, description="Номер заявки", examples=[42])
]
NEXT_STATUS = {
    TicketStatus.OPEN: TicketStatus.IN_PROGRESS,
    TicketStatus.IN_PROGRESS: TicketStatus.CLOSED,
}


class TicketDetails(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: Annotated[
        str, Field(min_length=1, max_length=200, examples=["Комната 205"])
    ]
    description: Annotated[
        str,
        Field(min_length=1, max_length=2000, examples=["Не работает розетка"]),
    ]


class TicketStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Annotated[TicketStatus, Field(examples=["in_progress"])]


class TicketView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(examples=[42])]
    # У заявок из первой ревизии базы не было автора и места.
    author_id: Annotated[int | None, Field(examples=[7])]
    location: Annotated[str | None, Field(examples=["Комната 205"])]
    description: Annotated[str, Field(examples=["Не работает розетка"])]
    status: Annotated[TicketStatus, Field(examples=["open"])]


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


def find_ticket(
    db: Database, user: AuthenticatedSession, ticket_id: int, *, lock: bool = False
) -> Ticket:
    statement = visible_tickets(user).where(Ticket.id == ticket_id)
    if lock:
        # Проверяем текущий статус под блокировкой, чтобы два запроса не перезаписали его.
        statement = statement.with_for_update()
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
    page: Annotated[
        int, Query(ge=1, le=1_000_000, description="Номер страницы", examples=[1])
    ] = 1,
    page_size: Annotated[
        int, Query(ge=1, le=100, description="Размер страницы", examples=[20])
    ] = 20,
    state: Annotated[
        TicketStatus | None,
        Query(alias="status", description="Фильтр по статусу", examples=["open"]),
    ] = None,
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


@router.put(
    "/{ticket_id}",
    summary="Исправить заявку или изменить её статус",
    responses={
        403: {"description": "Роль не разрешает это изменение"},
        404: {"description": "Заявка не найдена"},
        409: {"description": "Текущий статус не позволяет выполнить изменение"},
    },
)
def update_ticket(
    ticket_id: TicketId,
    data: TicketDetails | TicketStatusUpdate,
    user: CurrentSession,
    db: Database,
) -> TicketView:
    ticket = find_ticket(db, user, ticket_id, lock=True)
    if isinstance(data, TicketStatusUpdate):
        if user.role != Role.DUTY:
            raise HTTPException(403, "Менять статус заявки может дежурный")
        # Одинаковые запросы дежурного не должны продвигать заявку на два шага.
        if data.status not in (ticket.status, NEXT_STATUS.get(ticket.status)):
            raise HTTPException(
                409, "Статус меняется по порядку: открыта, в работе, закрыта"
            )
        ticket.status = data.status
    else:
        if user.role != Role.RESIDENT:
            raise HTTPException(403, "Место и описание заявки меняет её автор")
        if ticket.status != TicketStatus.OPEN:
            raise HTTPException(409, "Редактировать можно только открытую заявку")
        ticket.location = data.location
        ticket.description = data.description
    db.commit()
    return TicketView.model_validate(ticket)


@router.delete(
    "/{ticket_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить свою открытую заявку",
    responses={
        403: {"description": "Удалять заявки может их автор"},
        404: {"description": "Заявка не найдена"},
        409: {"description": "Заявка уже принята в работу или закрыта"},
    },
)
def delete_ticket(ticket_id: TicketId, user: CurrentSession, db: Database) -> Response:
    if user.role != Role.RESIDENT:
        raise HTTPException(403, "Удалять заявки может их автор")
    ticket = find_ticket(db, user, ticket_id, lock=True)
    if ticket.status != TicketStatus.OPEN:
        raise HTTPException(409, "Удалить можно только открытую заявку")
    db.delete(ticket)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
