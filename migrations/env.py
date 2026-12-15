from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from dormito.database import connect_to_postgres
from dormito.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def run_migrations_offline() -> None:
    """Сгенерировать SQL без подключения к PostgreSQL."""
    context.configure(
        dialect_name="postgresql",
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Обновить схему PostgreSQL до нужной ревизии."""
    engine = create_engine(
        "postgresql+psycopg://",
        creator=connect_to_postgres,
        poolclass=pool.NullPool,
        hide_parameters=True,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
