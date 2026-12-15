from fastapi import APIRouter, HTTPException, status

from .accounts import Account, Credentials, add_account
from .database import Database
from .errors import COMMON_RESPONSES
from .models import Role

router = APIRouter(prefix="/auth", tags=["Учётные записи"], responses=COMMON_RESPONSES)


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
