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

## Приложение Б. Разметка заготовки джобов test, build, publish

| Элемент заготовки | Пункт DoD 4 или «вспомогательный» | Что меняем под команду | Вопрос, если непонятно |
| --- | --- | --- | --- |
| `test`: `needs` | Вспомогательный | `lint` | — |
| `test`: `services.postgres` | Сервис-контейнер PostgreSQL, изолированное окружение | PostgreSQL `16` как в Compose; одноразовый экземпляр, проброс `5432`, ожидание `pg_isready` | — |
| `test`: `env` | Вспомогательный | `APP_ENV=dev`, тестовый `DATABASE_URL` на `localhost:5432`, без `.env` | — |
| `test`: установка менеджера и зависимостей | Вспомогательный | `astral-sh/setup-uv@v10.3.0`, Python 3.11 из `.python-version`, `uv sync --locked` | — |
| `test`: Migrations | Изолированное окружение; DoD 3 о схеме из миграций | `uv run alembic upgrade head` до тестов, первая миграция создаёт `tickets` | — |
| `test`: pytest с `--cov` | Автоматический запуск pytest и отчёт для проверки 60% | `uv run pytest --cov --cov-report=term-missing`; 60% проверяем по отчёту, без порога в workflow | — |
| `build`: `needs` | Вспомогательный | `[lint, secrets, test]` | — |
| `build`: Build image | Автоматическая сборка Docker-образа | Сборка существующего Dockerfile в `app:<SHA>` с `push: false`, экспорт в `image.tar` | — |
| `build`: Upload image | Вспомогательный | Только после push в `main`, артефакт `image` хранится один день | — |
| `publish`: `needs`, `if`, `permissions` | Вспомогательный | После `build` и только на push в `main`; права `packages: write` только в этом джобе | — |
| `publish`: Download image и Load image | Вспомогательный | Скачать `image` из текущего прогона и выполнить `docker load` | — |
| `publish`: login в GHCR | Вспомогательный | `ghcr.io`, встроенный `GITHUB_TOKEN` | — |
| `publish`: `meta` | Тег образа по SHA | `type=sha,format=long`, имя `ghcr.io/ubuntu183/app-conf-project-dormito-repair` | — |
| `publish`: Tag and push | Публикация Docker-образа в реестр | Присвоить реестровый тег загруженному образу и отправить через `docker push` | — |

**Путь образа у нас.** `build` собирает `app:<SHA>` и экспортирует `image.tar`. На push в `main` Actions передаёт архив артефактом `image`. `publish` загружает архив, назначает тег `sha-<полный SHA>` и отправляет образ в GHCR. Шаблон воркшопа №5 уже содержал сервис PostgreSQL, раннер для тестов, вызов pytest, сборку, push в GHCR и тег SHA. Заготовка воркшопа №6 добавляет миграции, отчёт покрытия и передачу образа. Достижение 60% подтверждается фактическим отчётом.
