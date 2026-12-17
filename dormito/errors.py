from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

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


def error_example(detail: str) -> dict[str, Any]:
    return {
        "description": detail,
        "content": {"application/json": {"example": {"detail": detail}}},
    }


COMMON_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {
        "description": "Некорректные данные",
        "model": ValidationProblem,
        "content": {
            "application/json": {
                "example": {
                    "detail": "Проверьте данные запроса",
                    "errors": [{"field": "body.email", "message": "Поле обязательно"}],
                },
            },
        },
    },
    "4XX": {"description": "Ошибка запроса"},
    500: {"description": "Внутренняя ошибка сервиса"},
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        fields = []
        for issue in error.errors():
            field = ".".join(map(str, issue["loc"]))
            message = MESSAGES.get(issue["type"], "Проверьте значение")
            if field == "body.email" and issue["type"] != "missing":
                message = "Укажите корректный email"
            fields.append(FieldError(field=field, message=message))
        problem = ValidationProblem(detail="Проверьте данные запроса", errors=fields)
        return JSONResponse(status_code=400, content=problem.model_dump())
