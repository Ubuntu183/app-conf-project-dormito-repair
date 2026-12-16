from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import Role, User
from .security import password_hash


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[EmailStr, Field(max_length=254, examples=["resident@example.com"])]
    password: Annotated[
        SecretStr, Field(min_length=12, max_length=128, examples=["ExamplePass123"])
    ]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.casefold()
        if len(normalized) > 254:
            raise ValueError("Адрес электронной почты слишком длинный")
        return normalized


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(examples=[7])]
    email: Annotated[str, Field(examples=["resident@example.com"])]
    role: Annotated[Role, Field(examples=["resident"])]


def add_account(db: Session, credentials: Credentials, role: Role) -> User | None:
    # Уникальность проверяет PostgreSQL, в том числе при одновременной регистрации.
    statement = (
        insert(User)
        .values(
            email=credentials.email,
            password_hash=password_hash.hash(credentials.password.get_secret_value()),
            role=role,
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User)
    )
    return db.scalar(statement)
