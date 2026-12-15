import logging
from traceback import format_tb
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException

logger = logging.getLogger("uvicorn.error")

MESSAGES = {
    "extra_forbidden": "Поле не поддерживается",
    "missing": "Поле обязательно",
    "string_too_short": "Значение слишком короткое",
    "string_too_long": "Значение слишком длинное",
    "too_short": "Значение слишком короткое",
    "too_long": "Значение слишком длинное",
    "int_parsing": "Ожидается целое число",
    "greater_than": "Число вне допустимого диапазона",
    "greater_than_equal": "Число вне допустимого диапазона",
    "less_than_equal": "Число вне допустимого диапазона",
    "enum": "Выберите одно из допустимых значений",
    "json_invalid": "Исправьте формат JSON",
}


class FieldError(BaseModel):
    field: str
    message: str


class ValidationProblem(BaseModel):
    detail: str
    errors: list[FieldError]


COMMON_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"description": "Некорректные данные", "model": ValidationProblem},
    "4XX": {"description": "Ошибка запроса"},
    500: {"description": "Внутренняя ошибка сервиса"},
}


def request_route(request: Request) -> str:
    return getattr(request.scope.get("route"), "path", "неизвестный маршрут")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        logger.warning("HTTP 400 %s %s", request.method, request_route(request))
        fields = []
        for issue in error.errors():
            field = ".".join(map(str, issue["loc"]))
            message = MESSAGES.get(issue["type"], "Проверьте значение")
            if field == "body.email" and issue["type"] != "missing":
                message = "Укажите корректный email"
            fields.append(FieldError(field=field, message=message))
        problem = ValidationProblem(detail="Проверьте данные запроса", errors=fields)
        return JSONResponse(status_code=400, content=problem.model_dump())

    @app.exception_handler(HTTPException)
    async def request_error(request: Request, error: HTTPException) -> Response:
        logger.warning(
            "HTTP %s %s %s", error.status_code, request.method, request_route(request)
        )
        return await http_exception_handler(request, error)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, error: Exception) -> JSONResponse:
        # Сообщения исключений могут содержать значения полей запроса или БД.
        logger.error(
            "HTTP 500 %s %s (%s)\n%s",
            request.method,
            request_route(request),
            type(error).__name__,
            "".join(format_tb(error.__traceback__, limit=6)),
        )
        return JSONResponse(status_code=500, content={"detail": "Внутренняя ошибка"})
