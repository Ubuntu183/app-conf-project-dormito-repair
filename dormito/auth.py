import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import delete, func, select

from .accounts import Account, Credentials, add_account
from .database import Database
from .errors import COMMON_RESPONSES
from .models import AccessSession, Role, User
from .security import token_digest, verify_password

SESSION_SECONDS = 3600
bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["Учётные записи"], responses=COMMON_RESPONSES)

BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


class SessionToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = SESSION_SECONDS


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_session(credentials: BearerCredentials, db: Database) -> AccessSession:
    if credentials is None or len(credentials.credentials) != 43:
        raise unauthorized("Требуется действующий токен доступа")

    access_session = db.scalar(
        select(AccessSession).where(
            AccessSession.token_digest == token_digest(credentials.credentials),
            AccessSession.expires_at > func.now(),
        )
    )
    if access_session is None:
        raise unauthorized("Требуется действующий токен доступа")
    return access_session


CurrentSession = Annotated[AccessSession, Depends(require_session)]


async def current_user(access_session: CurrentSession) -> User:
    return access_session.user


CurrentUser = Annotated[User, Depends(current_user)]


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Зарегистрировать жильца",
    responses={409: {"description": "Пользователь с таким email уже зарегистрирован"}},
)
def register(credentials: Credentials, db: Database) -> Account:
    user = add_account(db, credentials, Role.RESIDENT)
    if user is None:
        raise HTTPException(409, "Пользователь с таким email уже зарегистрирован")
    db.commit()
    return Account.model_validate(user)


@router.post(
    "/login",
    summary="Войти по email и паролю",
    responses={401: {"description": "Неверный email или пароль"}},
)
def login(credentials: Credentials, db: Database, response: Response) -> SessionToken:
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
    response.headers["Cache-Control"] = "no-store"
    return SessionToken(access_token=token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Завершить текущий сеанс",
    responses={401: {"description": "Требуется действующий токен доступа"}},
)
def logout(access_session: CurrentSession, db: Database) -> Response:
    db.delete(access_session)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
