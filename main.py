import logging
import tomllib
from pathlib import Path

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from dormito.auth import router as auth_router
from dormito.errors import install_error_handlers
from dormito.tickets import router as tickets_router
from settings import settings

with Path(__file__).with_name("pyproject.toml").open("rb") as metadata:
    APP_VERSION = tomllib.load(metadata)["project"]["version"]

app = FastAPI(
    title="DormitoRepair",
    description="API приложения для заявок на ремонт в общежитии.",
    version=APP_VERSION,
    docs_url="/docs" if settings.app_env == "dev" else None,
    redoc_url="/redoc" if settings.app_env == "dev" else None,
    openapi_url="/openapi.json" if settings.app_env == "dev" else None,
)
install_error_handlers(app)
app.include_router(auth_router)
app.include_router(tickets_router)

TEAM_NAME = "dormito-repair"
SERVICE_TAG = "Служебные"
logger = logging.getLogger("uvicorn.error")


@app.get("/", tags=[SERVICE_TAG], summary="Проверка ответа приложения")
async def root():
    """Проверяет, что приложение отвечает на запросы."""
    return {"message": "Hello World"}


@app.get(
    "/health",
    tags=[SERVICE_TAG],
    summary="Состояние приложения",
    responses={503: {"description": "База данных недоступна"}},
)
def health_check():
    """Проверяет подключение к PostgreSQL и выполнение SELECT 1."""
    try:
        with psycopg.connect(
            settings.database_url.get_secret_value(),
            connect_timeout=settings.db_connect_timeout,
        ) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as error:
        logger.warning(
            "Проверка PostgreSQL завершилась ошибкой %s (SQLSTATE: %s)",
            type(error).__name__,
            error.sqlstate or "—",
        )
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "unavailable"},
        )

    return {"status": "healthy", "database": "ok"}


@app.get("/version", tags=[SERVICE_TAG], summary="Версия приложения")
async def version():
    """Версия приложения и имя команды."""
    return {"version": app.version, "team": TEAM_NAME}
