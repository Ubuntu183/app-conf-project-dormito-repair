ARG PYTHON_VERSION=3.11
FROM python:${PYTHON_VERSION}-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /bin/uv

WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never \
    UV_NO_CACHE=1

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM python:${PYTHON_VERSION}-slim

RUN useradd --system --user-group --no-create-home appuser \
    && install -d -m 700 -o appuser -g appuser /app/logs
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY main.py settings.py app_logging.py pyproject.toml alembic.ini ./
COPY dormito ./dormito
COPY migrations ./migrations
COPY web ./web

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=4).close()"]

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
