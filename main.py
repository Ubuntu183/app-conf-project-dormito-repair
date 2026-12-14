import logging
import os

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(
    title="DormitoRepair",
    description="API приложения для заявок на ремонт в общежитии.",
    version="0.2.0",
)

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
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "DATABASE_URL is not set"},
        )

    try:
        with psycopg.connect(database_url, connect_timeout=3) as connection:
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
