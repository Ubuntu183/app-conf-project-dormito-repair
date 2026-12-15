from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session

from dormito.database import engine


@pytest.fixture
def database() -> Iterator[Session]:
    with engine.connect() as connection, connection.begin() as transaction:
        # Коммиты внутри теста освобождают SAVEPOINT, а его данные откатятся целиком.
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as session:
            yield session
        transaction.rollback()
