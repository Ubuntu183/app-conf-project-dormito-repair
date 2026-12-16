from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from .auth import CurrentSession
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
