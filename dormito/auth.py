import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from .accounts import Account, Credentials, add_account
from .database import Database
from .errors import COMMON_RESPONSES, error_example
from .models import AccessSession, Role, User
from .security import token_digest, verify_password

SESSION_SECONDS = 3600
# 32 случайных байта в URL-безопасной кодировке Base64 без знаков заполнения.
TOKEN_LENGTH = 43
bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["Учётные записи"], responses=COMMON_RESPONSES)

BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


class SessionToken(BaseModel):
    access_token: str = Field(examples=["<токен из ответа сервера>"])
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = SESSION_SECONDS


class CurrentAccount(BaseModel):
    id: int = Field(examples=[7])
    role: Role = Field(examples=["resident"])


@dataclass(frozen=True)
class AuthenticatedSession:
    token_digest: str
    user_id: int
    role: Role


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_session(
    credentials: BearerCredentials, db: Database, request: Request
) -> AuthenticatedSession:
    if credentials is None or len(credentials.credentials) != TOKEN_LENGTH:
        raise unauthorized("Требуется действующий токен доступа")

    digest = token_digest(credentials.credentials)
    statement = (
        select(AccessSession.user_id, User.role)
        .join(AccessSession.user)
        .where(
            AccessSession.token_digest == digest,
            AccessSession.expires_at > func.now(),
        )
    )
    # Освобождаем соединение до передачи запроса обработчику.
    with db.begin():
        account = db.execute(statement).one_or_none()
    if account is None:
        raise unauthorized("Требуется действующий токен доступа")
    user_id, role = account
    request.state.user_id = user_id
    return AuthenticatedSession(token_digest=digest, user_id=user_id, role=role)


CurrentSession = Annotated[AuthenticatedSession, Depends(require_session)]


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Зарегистрировать жильца",
    responses={409: error_example("Пользователь с таким email уже зарегистрирован")},
)
def register(credentials: Credentials, db: Database, request: Request) -> Account:
    user = add_account(db, credentials, Role.RESIDENT)
    if user is None:
        raise HTTPException(409, "Пользователь с таким email уже зарегистрирован")
    db.commit()
    request.state.user_id = user.id
    return Account.model_validate(user)


@router.post(
    "/login",
    summary="Войти по email и паролю",
    responses={401: error_example("Неверный email или пароль")},
)
def login(
    credentials: Credentials, db: Database, request: Request, response: Response
) -> SessionToken:
    user = db.scalar(select(User).where(User.email == credentials.email))
    password = credentials.password.get_secret_value()
    stored_hash = user.password_hash if user is not None else None
    if not verify_password(password, stored_hash) or user is None:
        raise unauthorized("Неверный email или пароль")

    db.execute(
        delete(AccessSession).where(
            AccessSession.user_id == user.id,
            AccessSession.expires_at <= func.now(),
        )
    )
    token = secrets.token_urlsafe(32)
    db.add(
        AccessSession(
            token_digest=token_digest(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(seconds=SESSION_SECONDS),
        )
    )
    db.commit()
    request.state.user_id = user.id
    response.headers["Cache-Control"] = "no-store"
    return SessionToken(access_token=token)


@router.get(
    "/me",
    summary="Получить ID и роль текущего пользователя",
    responses={401: error_example("Требуется действующий токен доступа")},
)
def current_account(
    access_session: CurrentSession, response: Response
) -> CurrentAccount:
    response.headers["Cache-Control"] = "no-store"
    return CurrentAccount(id=access_session.user_id, role=access_session.role)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Завершить текущий сеанс",
    responses={401: error_example("Требуется действующий токен доступа")},
)
def logout(access_session: CurrentSession, db: Database) -> Response:
    db.execute(
        delete(AccessSession).where(
            AccessSession.token_digest == access_session.token_digest
        )
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
