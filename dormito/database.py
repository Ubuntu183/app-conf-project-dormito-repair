from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from settings import settings


def connect_to_postgres() -> psycopg.Connection:
    return psycopg.connect(
        settings.database_url.get_secret_value(),
        connect_timeout=settings.db_connect_timeout,
    )


engine = create_engine(
    "postgresql+psycopg://",
    creator=connect_to_postgres,
    pool_pre_ping=True,
    pool_size=16,
    max_overflow=8,
    hide_parameters=True,
)
session_factory = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with session_factory() as session:
        yield session


Database = Annotated[Session, Depends(get_db)]
