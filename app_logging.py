import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from time import perf_counter
from uuid import uuid4

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.contextvars import bind_contextvars, merge_contextvars, reset_contextvars

from settings import settings

REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")

app_logger = logging.getLogger("dormitorepair")
app_logger.setLevel(settings.log_level)
app_logger.propagate = False
app_logger.addHandler(logging.StreamHandler(sys.stdout))
if settings.app_log_file is not None:
    # На сервере один процесс Uvicorn пишет JSON в том с ограничением объёма.
    app_logger.addHandler(
        RotatingFileHandler(
            settings.app_log_file,
            maxBytes=10 * 1024 * 1024,
            backupCount=4,
            encoding="utf-8",
        )
    )
log = structlog.wrap_logger(
    app_logger,
    wrapper_class=structlog.stdlib.BoundLogger,
    processors=[
        merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
        structlog.processors.JSONRenderer(ensure_ascii=False),
    ],
)


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        provided = Headers(scope=scope).getlist("X-Request-ID")
        request_id = (
            provided[0]
            if len(provided) == 1 and REQUEST_ID_PATTERN.fullmatch(provided[0])
            else uuid4().hex
        )
        context = bind_contextvars(request_id=request_id, method=scope["method"])
        started_at = perf_counter()
        status_code: int | None = None
        error_type: str | None = None

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as error:  # noqa: BLE001
            # Сообщение исключения может содержать пароль, токен или значения полей.
            error_type = type(error).__name__
            if status_code is not None:
                raise RuntimeError("Передача ответа прервана") from None
            response = JSONResponse({"detail": "Внутренняя ошибка"}, status_code=500)
            await response(scope, receive, send_with_request_id)
        finally:
            try:
                level = logging.INFO
                if error_type or status_code is None or status_code >= 500:
                    level = logging.ERROR
                elif status_code >= 400:
                    level = logging.WARNING
                log.log(
                    level,
                    "request finished",
                    # Шаблон маршрута исключает query и значения неизвестных путей.
                    path=getattr(scope.get("route"), "path", "неизвестный маршрут"),
                    status_code=status_code,
                    duration_ms=round((perf_counter() - started_at) * 1000, 1),
                    user_id=scope.get("state", {}).get("user_id"),
                    error_type=error_type,
                )
            finally:
                reset_contextvars(**context)
