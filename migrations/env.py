from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

from settings import settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

database_url = make_url(settings.database_url.get_secret_value()).set(
    drivername="postgresql+psycopg"
)


def run_migrations_offline() -> None:
    """Сгенерировать SQL без подключения к PostgreSQL."""
    context.configure(
        url=database_url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Обновить схему PostgreSQL до нужной ревизии."""
    engine = create_engine(
        database_url,
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": settings.db_connect_timeout},
    )
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
