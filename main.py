from fastapi import FastAPI

app = FastAPI(
    title="DormitoRepair",
    description="API приложения для заявок на ремонт в общежитии.",
    version="0.2.0",
)

TEAM_NAME = "dormito-repair"
SERVICE_TAG = "Служебные"


@app.get("/", tags=[SERVICE_TAG], summary="Проверка ответа приложения")
async def root():
    """Проверяет, что приложение отвечает на запросы."""
    return {"message": "Hello World"}


@app.get("/health", tags=[SERVICE_TAG], summary="Состояние приложения")
async def health_check():
    """Возвращает текущий статус приложения."""
    return {"status": "healthy"}


@app.get("/version", tags=[SERVICE_TAG], summary="Версия приложения")
async def version():
    """Версия приложения и имя команды."""
    return {"version": app.version, "team": TEAM_NAME}
