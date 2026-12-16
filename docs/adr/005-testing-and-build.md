# ADR 005: Тестирование и сборка

## Статус

**Принято**

## Дата

2026-12-15

## Участники принятия решения

- Артём Сароян — ведущий ADR и владелец репозитория.
- Игорь Дерюгин — ведущий тест-плана, запрошен для ревью ADR.
- Владислав Грязных — ведущий разметки заготовки CI.

## Контекст

DormitoRepair — API заявок на ремонт в общежитии. Основная ветка на момент воркшопа — `496b10e`, результат практики №5.

**Характеристики проекта**

- Команда из трёх человек. Срок проекта — 16 недель.
- Trunk-Based Development с короткими ветками от `main` и squash-merge после ревью (ADR 001).
- uv, `uv.lock` и Python 3.11 в `.python-version` и Dockerfile (ADR 002).
- `pydantic-settings` загружает переменные окружения и локальный `.env`. `DATABASE_URL` обязателен. Версия берётся из `[project].version` в `pyproject.toml` (ADR 003).
- В `protect-main` обязательны `lint` и `secrets` из GitHub Actions. Файла CODEOWNERS нет. Замеры из ADR 004 для PR — 14 с у `lint`, 7 с у `secrets`. [Замер](https://github.com/Ubuntu183/app-conf-project-dormito-repair/actions/runs/49594037804)
- На чистой `main`, без `DATABASE_URL` и без локального `.env`, `import main` завершился с кодом 1: `Ошибка конфигурации DormitoRepair`, `DATABASE_URL: Field required`. Рабочее дерево осталось чистым.
- Сервис `db` использует `postgres:16`, `POSTGRES_DB=app`, пользователя `postgres` по умолчанию и порт `5432` внутри сети Compose. `POSTGRES_USER` отдельно не задан. Хостового порта у `db` нет, данные лежат в именованном томе `pgdata`. Пароль поступает из окружения.
- Команда проверяла HTTP и отказ PostgreSQL вручную на практике №4. В `main` пока нет автоматических тестов pytest. [Проверки](https://github.com/Ubuntu183/app-conf-project-dormito-repair/issues/18)

**Проблема**

1. В приложении А — 12 поведений, включая будущую проверку первой миграции.
2. Две строки требуют живой PostgreSQL, ветка `503` использует недоступный адрес.
3. За рамками плана остаются дополнительные формы DSN, сбои после установления соединения и будущий CRUD.

**Критерии ADR 005.** Воспроизводимость чистой базы, соответствие PostgreSQL стека, схема из миграций, полезное покрытие кода, локальный запуск на разных ОС, время сигнала CI и стоимость поддержки.

## Рассмотренные варианты

| Критерий | A. Подмена подключения | B. Сервис PostgreSQL в CI | C. Testcontainers |
| --- | --- | --- | --- |
| Изоляция и повторяемость | Фикстуры Python, состояния базы нет | Свежий сервис на каждый прогон, локально одноразовый контейнер | Свежий контейнер из фикстуры |
| Версия и схема | Можно проверить обработку имитированных ошибок. PostgreSQL и миграции не проверяются | PostgreSQL 16, схема из Alembic | PostgreSQL 16 и Alembic при явной настройке фикстуры |
| DoD 4 — сервис-контейнер | Нужен отдельный интеграционный прогон с сервисом | Выполняется через `services.postgres` | Потребуется отдельный сервис GitHub Actions либо переход на B |
| Охват | Проверки HTTP и настроек, без поведения живой БД | Доступность БД, миграции и код поверх схемы | Тот же охват при корректных фикстурах |
| Запуск на Windows, macOS и Linux | Без Docker, нужен Python | Docker локально либо выделенная тестовая PostgreSQL 16 | Нужен доступ к Docker API |
| Время сигнала | Ожидания контейнера нет | Ожидание готовности PostgreSQL после короткого `lint` | Запуск контейнера происходит внутри pytest |
| Поддержка | Поддерживать подмену подключения | Сервис GitHub Actions и две команды uv | Дополнительная библиотека, фикстуры и доступ к Docker API |

### Вариант A: Тесты с подменой подключения

**Суть.** Тесты заменяют подключение управляемой заглушкой.

**Плюсы.** Быстрый запуск в Python, простое воспроизведение отказов.

**Минусы.** Тесты не проверяют драйвер, взаимодействие с PostgreSQL и схему после миграций.

**Подходит ли нам** — для отдельных проверок приложения, с отдельным интеграционным прогоном для DoD.

### Вариант B: PostgreSQL как сервис GitHub Actions

**Суть.** GitHub Actions поднимает одноразовую PostgreSQL 16 рядом с раннером. Локальный прогон использует отдельный экземпляр.

**Плюсы.** Реальный драйвер, версия из Compose, чистая база и явная последовательность миграций.

**Минусы.** Нужно дождаться готовности базы. Полный локальный запуск требует Docker либо отдельной PostgreSQL.

**Подходит ли нам** — да. Вариант закрывает тест-план и соответствует заготовке курса.

### Вариант C: Контейнер из тестов

**Суть.** Фикстура Testcontainers поднимает PostgreSQL и передаёт адрес тестам.

**Плюсы.** Один механизм запуска тестовой БД на ноутбуке и в CI, порты назначаются автоматически.

**Минусы.** Нужны библиотека, доступ к Docker API и поддержка старта и завершения контейнера.

**Подходит ли нам** — возможен для будущих наборов интеграционных тестов. На этом этапе DoD и заготовке соответствует вариант B.

## Решение

Выбираем **вариант B**.

1. **Тестовая база.** В CI `test` работает на Ubuntu с сервисом PostgreSQL 16. Через опубликованный порт раннер обращается к `localhost:5432`. На ноутбуке используем отдельный контейнер на `127.0.0.1:55432`: рабочий Compose не публикует порт БД, а данные разработки хранятся в `pgdata`. Настройки тестов поступают из окружения.
2. **Миграции.** Сначала `alembic upgrade head`, затем pytest. Alembic создаёт таблицу `tickets` с `id` и обязательным `description` из предметной области проекта. Тесты проверяют готовую схему. При запуске стека Compose сначала ждёт готовности PostgreSQL, затем запускает одноразовый сервис `migrate`. После его успешного выполнения запускается `app`.
3. **Покрытие.** Измеряем строки приложения: `main.py`, `settings.py` и будущие модули самого сервиса. Исключаем `tests/`, `migrations/`, `venv/`, `.venv/`. В CI публикуем `term-missing` без порога. В [прогоне PR](https://github.com/Ubuntu183/app-conf-project-dormito-repair/actions/runs/49606643939) отчёт показал `TOTAL            53      7    87%` и `15 passed` (измерено). Целевые 60% достигнуты.
4. **Порядок и одна сборка.** `test` зависит от `lint`: по исходному замеру линтинг добавляет около 14 с до старта тестов и отсеивает ошибки стиля и типов до запуска базы. `secrets` выполняется параллельно с `lint`. `build` ждёт `lint`, `secrets` и `test`. `publish` получает архив собранного в `build` образа только на push в `main`. `test` занял 34 с, `build` — 27 с (измерено). На первом зелёном прогоне результат `test` появился через 59 с после создания прогона PR.
5. **Теги.** В GHCR публикуем `sha-<полный SHA коммита main>` через `type=sha,format=long`. Версия API по ADR 003 остаётся в `pyproject.toml`.
6. **Как запустить тесты локально.**

Полный набор тестов использует отдельную PostgreSQL 16. На ноутбуке запустите одноразовый контейнер `dormito-p6-test-db` на порту `55432`, доступном только с локальной машины. Команды выполняются из корня репозитория.

```bash
(
  set -e
  uv sync --locked
  docker run -d --name dormito-p6-test-db -e POSTGRES_PASSWORD=postgres -p 127.0.0.1:55432:5432 postgres:16
  trap 'docker rm -fv dormito-p6-test-db' EXIT
  for attempt in {1..30}; do
    if docker exec dormito-p6-test-db pg_isready -h 127.0.0.1 -U postgres; then break; fi
    sleep 1
  done
  docker exec dormito-p6-test-db pg_isready -h 127.0.0.1 -U postgres
  export APP_ENV=dev
  test_password=postgres
  export DATABASE_URL="postgresql://postgres:${test_password}@127.0.0.1:55432/postgres"
  uv run alembic upgrade head
  uv run pytest --cov --cov-report=term-missing
)
```

```powershell
& {
    uv sync --locked
    if ($LASTEXITCODE -ne 0) { throw 'uv sync завершился ошибкой' }
    docker run -d --name dormito-p6-test-db -e POSTGRES_PASSWORD=postgres -p 127.0.0.1:55432:5432 postgres:16
    if ($LASTEXITCODE -ne 0) { throw 'Тестовый контейнер не запущен' }
    $previousUrl = $env:DATABASE_URL
    $previousMode = $env:APP_ENV
    try {
        for ($attempt = 1; $attempt -le 30; $attempt++) {
            docker exec dormito-p6-test-db pg_isready -h 127.0.0.1 -U postgres
            if ($LASTEXITCODE -eq 0) { break }
            Start-Sleep -Seconds 1
        }
        if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL не готова' }
        $testPassword = 'postgres'
        $env:APP_ENV = 'dev'
        $env:DATABASE_URL = "postgresql://postgres:${testPassword}@127.0.0.1:55432/postgres"
        uv run alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'Миграции завершились ошибкой' }
        uv run pytest --cov --cov-report=term-missing
        if ($LASTEXITCODE -ne 0) { throw 'Тесты завершились ошибкой' }
    } finally {
        $env:DATABASE_URL = $previousUrl
        $env:APP_ENV = $previousMode
        docker rm -fv dormito-p6-test-db
    }
}
```

Без Docker можно задать `DATABASE_URL` для выделенной тестовой PostgreSQL 16, выставить `APP_ENV=dev` и выполнить те же команды `uv`. Без доступной PostgreSQL можно проверить SQL миграций командой `uv run alembic upgrade head --sql` с `DATABASE_URL=postgresql://127.0.0.1/offline`; полный прогон выполняется в CI.

## Обоснование решения

1. Чистый экземпляр той же основной версии PostgreSQL проверяет драйвер и SQL проекта в воспроизводимом окружении.
2. Последовательность миграций и тестов выявляет несогласованность схемы. Запрос к новому столбцу без миграции должен упасть в `pytest`, если тест вызывает этот запрос. Красный обязательный `test` блокирует merge.
3. Отдельные джобы дают самостоятельные результаты линтинга, секретов, тестов и сборки. На PR выполняются четыре проверки. После слияния новый прогон на `main` публикует образ из его `build`.
4. Вариант выполняет пункты DoD 4 об изолированных автоматических тестах с PostgreSQL, сборке, публикации и теге. Достижение целевого покрытия подтверждаем измерением.

## Последствия

В [compose.yaml](../../compose.yaml) для миграций выделен сервис `migrate`. Он использует тот же образ и адрес PostgreSQL, что и `app`. Условие `service_completed_successfully` разрешает запуск `app` только после успешного выполнения `alembic upgrade head`.

При проверке версии `0.3.0` команда `docker compose up --build` подняла стек на чистом томе с первого раза. Alembic создал таблицу `tickets` в ревизии `dce99e7bca41` и применил миграцию `6e3bc41d8a20`. После `docker compose down` с сохранением тома второй запуск `docker compose up` прошёл без изменений схемы. Ревизия осталась `6e3bc41d8a20 (head)`. В обоих случаях `GET /health` вернул HTTP `200` и `{"status":"healthy","database":"ok"}`.

Первый прогон PR прошёл успешно, Publish пропущен по условию события. Журнал PostgreSQL содержал сообщения о роли root: проверка готовности использовала пользователя по умолчанию. После замера в pg_isready явно указаны пользователь и база postgres.

В `uv.lock` закреплена SQLAlchemy 2.1.8. Alembic и ORM создают подключение через одну функцию с драйвером psycopg 3 и общим `DATABASE_URL`. Pre-commit на практике использует конфигурацию ADR 003. Вариант базы, порядок джобов и тег совпали с решением воркшопа.

Тесты отказа импорта запускают отдельный процесс Python. Отчёт покрытия pytest измеряет основной процесс, поэтому колонки `Missing` для `settings.py` включают строки обработчика, который проверяют эти тесты.

### Положительные (+)

- Схема в CI и локальном прогоне создаётся одним и тем же набором миграций.
- По полному SHA образа можно открыть исходный коммит и связанный прогон.
- `DATABASE_URL` сохраняет формат `postgresql://`. Для Alembic явно назначаем диалект `postgresql+psycopg`; `/health` продолжает передавать исходный URI psycopg 3. Формат адреса в `.env.example`, Compose и workflow общий.

### Отрицательные (-)

- Чистый старт PostgreSQL добавляет время к тестам. Хранение архива расходует квоту Actions.
- Для локальных интеграционных тестов нужна тестовая PostgreSQL.

### Риски и митигация

| Риск | Вероятность | Влияние | Митигация |
| --- | --- | --- | --- |
| Тесты записывают данные в рабочую базу | Средняя | Высокое | Для тестов отдельная PostgreSQL и явный `DATABASE_URL` |
| Локальные тесты стартуют раньше PostgreSQL | Средняя | Среднее | Дождаться `pg_isready`, затем выполнить миграции и pytest |
| Изменение схемы осталось без миграции | Средняя | Высокое | Тестировать запрос на чистой схеме после Alembic |
| Не хватает квоты артефактов | Низкая | Среднее | Выгружать образ только на push в `main`, хранить один день |
| Недоступны actions или запись в GHCR | Низкая | Высокое | Сверить политику Actions и право `packages: write`, проверить тег после push |

## Связь с другими ADR

- [ADR 001](001-branching-strategy.md) — обязательные проверки и squash-merge в `main`.
- [ADR 002](002-dependency-manager.md) — uv, Python 3.11 и lock-файл.
- [ADR 003](003-configuration.md) — обязательные настройки и источник версии приложения.
- [ADR 004](004-ci-pipeline.md) — уточняем порядок и путь образа из п. 1 и тег из п. 6.

## Источники

- [Раздел 4 Definition of Done](https://github.com/andrey-limasov/app-conf/blob/main/definition-of-done.md)
- [Материалы воркшопа №6](https://github.com/andrey-limasov/app-conf/blob/main/workshops/workshop6/workshop6-materials.md)
- [FastAPI TestClient](https://fastapi.tiangolo.com/tutorial/testing/)
- [GitHub Actions: сервис PostgreSQL](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)
- [Alembic: создание и применение миграций](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
- [Coverage.py: источники покрытия](https://coverage.readthedocs.io/en/latest/source.html)
- [Docker: передача образа между джобами](https://docs.docker.com/build/ci/github-actions/share-image-jobs/)
- [Docker Metadata Action: тег SHA](https://github.com/docker/metadata-action#typesha)

## История изменений

| Дата | Статус | Изменения | Автор |
| --- | --- | --- | --- |
| 2026-12-15 | Предложено | Тест-план, разметка джобов, выбор PostgreSQL и путь образа | Артём Сароян, Игорь Дерюгин, Владислав Грязных |
| 2026-12-15 | Принято | Практика №6: Alembic, тесты, замеры и способ передачи образа | Игорь Дерюгин |
| 2026-12-16 | Принято | Проверка запуска Compose на чистом томе и с сохранённой базой | Владислав Грязных |

## Приложение А. Тест-план

Источник — `main.py` и `settings.py` из `main` на `496b10e`. Миграцию из строки 12 добавляем на практике №6.

| № | Поведение | Где в коде | Тип | Нужна база | Что проверяем | Джоб |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `GET /` | `main.py`, `root` | integration | нет | `200`, тело `{"message": "Hello World"}` | `test`: `test_root` |
| 2 | `GET /version` | `main.py`, `version` | integration | нет | `200`, `version` из `pyproject.toml`, `team` — `dormito-repair` | `test`: `test_version` |
| 3 | `GET /health`, база доступна | `main.py`, `health_check` | integration | да | `200`, `status=healthy`, `database=ok` после `SELECT 1` | `test`: `test_health_ok` |
| 4 | `GET /health`, база недоступна | `main.py`, `health_check` | integration | нет, адрес с закрытым портом | `503`, `status=unhealthy`, `database=unavailable` | `test`: `test_health_database_unavailable` |
| 5 | Отказ старта без `DATABASE_URL` | `settings.py`, `Settings` | unit | нет | Импорт в отдельном процессе завершается с кодом `1` и сообщением `DATABASE_URL: Field required` без `.env` | `test`: `test_import_rejects_invalid_settings[missing-dsn]` |
| 6 | Недопустимый `APP_ENV` | `settings.py`, `Settings` | unit | нет | Код `1`, ошибка указывает `APP_ENV` и допустимые значения `dev`, `prod` | `test`: `test_import_rejects_invalid_settings[invalid-mode]` |
| 7 | Некорректный адрес БД | `settings.py`, `validate_database_url` | unit | нет | Код `1`, ошибка `ожидается строка подключения PostgreSQL`, введённое значение скрыто | `test`: `test_import_rejects_invalid_settings[invalid-dsn]` |
| 8 | Таймаут подключения меньше 1 | `settings.py`, `db_connect_timeout` | unit | нет | Код `1`, сообщение для `DB_CONNECT_TIMEOUT` | `test`: `test_import_rejects_invalid_settings[invalid-timeout]` |
| 9 | `GET /docs` | `main.py`, `FastAPI(docs_url=...)` | integration | нет | В `dev` — `200` и Swagger UI; в `prod` — `404` | `test`: `test_api_documentation[/docs-dev]`, `test_api_documentation[/docs-prod]` |
| 10 | `GET /redoc` | `main.py`, `FastAPI(redoc_url=...)` | integration | нет | В `dev` — `200` и ReDoc; в `prod` — `404` | `test`: `test_api_documentation[/redoc-dev]`, `test_api_documentation[/redoc-prod]` |
| 11 | `GET /openapi.json` | `main.py`, `FastAPI(openapi_url=...)` | integration | нет | В `dev` — `200`, в схеме есть `/`, `/health`, `/version`; в `prod` — `404` | `test`: `test_api_documentation[/openapi.json-dev]`, `test_api_documentation[/openapi.json-prod]` |
| 12 | Миграции применились | `migrations/versions/` | integration | да | После `alembic upgrade head` `alembic_version.version_num` совпадает с `head` из файлов миграций, запрос читает `tickets.id` и `tickets.description` | `test`: `test_migrations_applied` |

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
