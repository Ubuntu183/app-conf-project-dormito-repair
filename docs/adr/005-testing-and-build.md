## Приложение А. Тест-план

Источник — `main.py` и `settings.py` из `main` на `496b10e`. Миграцию из строки 12 добавляем на практике №6.

| № | Поведение | Где в коде | Тип | Нужна база | Что проверяем | Джоб |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `GET /` | `main.py`, `root` | integration | нет | `200`, тело `{"message": "Hello World"}` | `test` |
| 2 | `GET /version` | `main.py`, `version` | integration | нет | `200`, `version` из `pyproject.toml`, `team` — `dormito-repair` | `test` |
| 3 | `GET /health`, база доступна | `main.py`, `health_check` | integration | да | `200`, `status=healthy`, `database=ok` после `SELECT 1` | `test` |
| 4 | `GET /health`, база недоступна | `main.py`, `health_check` | integration | нет, адрес с закрытым портом | `503`, `status=unhealthy`, `database=unavailable` | `test` |
| 5 | Отказ старта без `DATABASE_URL` | `settings.py`, `Settings` | unit | нет | Импорт в отдельном процессе завершается с кодом `1` и сообщением `DATABASE_URL: Field required` без `.env` | `test` |
| 6 | Недопустимый `APP_ENV` | `settings.py`, `Settings` | unit | нет | Код `1`, ошибка указывает `APP_ENV` и допустимые значения `dev`, `prod` | `test` |
| 7 | Некорректный адрес БД | `settings.py`, `validate_database_url` | unit | нет | Код `1`, ошибка `ожидается строка подключения PostgreSQL`, введённое значение скрыто | `test` |
| 8 | Таймаут подключения меньше 1 | `settings.py`, `db_connect_timeout` | unit | нет | Код `1`, сообщение для `DB_CONNECT_TIMEOUT` | `test` |
| 9 | `GET /docs` | `main.py`, `FastAPI(docs_url=...)` | integration | нет | В `dev` — `200` и Swagger UI; в `prod` — `404` | `test` |
| 10 | `GET /redoc` | `main.py`, `FastAPI(redoc_url=...)` | integration | нет | В `dev` — `200` и ReDoc; в `prod` — `404` | `test` |
| 11 | `GET /openapi.json` | `main.py`, `FastAPI(openapi_url=...)` | integration | нет | В `dev` — `200`, в схеме есть `/`, `/health`, `/version`; в `prod` — `404` | `test` |
| 12 | Миграции применились | `migrations/versions/` | integration | да | После `alembic upgrade head` существуют `alembic_version` и `tickets`; запрос читает созданные столбцы | `test` |

**Останется непокрытым.** Пустой DSN как отдельный вход валидатора, формы валидных DSN вне используемого URI и сбои БД после успешного подключения. Создание и обработка заявок войдут в тест-план вместе с CRUD.
