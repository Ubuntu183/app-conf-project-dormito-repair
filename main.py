import tomllib
from pathlib import Path

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app_logging import RequestLoggingMiddleware, log
from dormito.auth import router as auth_router
from dormito.errors import install_error_handlers
from dormito.tickets import router as tickets_router
from settings import settings

with Path(__file__).with_name("pyproject.toml").open("rb") as metadata:
    APP_VERSION = tomllib.load(metadata)["project"]["version"]

app = FastAPI(
    title="DormitoRepair",
    description=(
        "Жильцы подают заявки на ремонт и следят за их статусом. "
        "Дежурные работают с очередью и меняют статус заявок. "
        "Документация доступна по /docs при APP_ENV=dev. "
        "Для опубликованной версии схема доступна в артефакте openapi прогона CI."
    ),
    version=APP_VERSION,
    docs_url="/docs" if settings.app_env == "dev" else None,
    redoc_url="/redoc" if settings.app_env == "dev" else None,
    openapi_url="/openapi.json" if settings.app_env == "dev" else None,
)
app.add_middleware(RequestLoggingMiddleware)
install_error_handlers(app)
app.include_router(auth_router)
app.include_router(tickets_router)
app.mount(
    "/ui", StaticFiles(directory=Path(__file__).with_name("web"), html=True), name="ui"
)

TEAM_NAME = "dormito-repair"
SERVICE_TAG = "Служебные"


@app.get(
    "/",
    tags=[SERVICE_TAG],
    summary="Проверка ответа приложения",
    responses={
        200: {"content": {"application/json": {"example": {"message": "Hello World"}}}}
    },
)
async def root():
    """Проверяет, что приложение отвечает на запросы."""
    return {"message": "Hello World"}


@app.get(
    "/health",
    tags=[SERVICE_TAG],
    summary="Состояние приложения",
    responses={
        200: {
            "content": {
                "application/json": {"example": {"status": "healthy", "database": "ok"}}
            }
        },
        503: {
            "description": "База данных недоступна",
            "content": {
                "application/json": {
                    "example": {"status": "unhealthy", "database": "unavailable"}
                }
            },
        },
    },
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
        log.warning(
            "database unavailable",
            path="/health",
            error_type=type(error).__name__,
            sqlstate=error.sqlstate,
        )
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "unavailable"},
        )

    return {"status": "healthy", "database": "ok"}


@app.get(
    "/version",
    tags=[SERVICE_TAG],
    summary="Версия приложения",
    responses={
        200: {
            "content": {
                "application/json": {
                    "example": {"version": APP_VERSION, "team": TEAM_NAME}
                }
            }
        }
    },
)
async def version():
    """Версия приложения и имя команды."""
    return {"version": app.version, "team": TEAM_NAME}
