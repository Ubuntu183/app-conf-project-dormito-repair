# DormitoRepair

DormitoRepair — приложение для заявок на ремонт в общежитии. Жители сообщают о поломках и отслеживают статус своих заявок. Дежурные ведут очередь заявок и отмечают ход ремонта.

## Команда

- Влад Грязных (@Vlad230103) — тимлид
- Артём Сароян (@Ubuntu183) — техлид и владелец репозитория
- Игорь Дерюгин (@IgrickI) — разработчик, мастер линий

## Стек технологий

- Python 3.11
- FastAPI
- pydantic-settings
- PostgreSQL 16
- SQLAlchemy и Alembic
- uv
- Docker
- GitHub Actions
- Nginx и structlog на стенде

## Версия 0.3.1

Жилец создаёт заявки, отслеживает ремонт и может исправить или удалить свою открытую заявку. Дежурный ведёт общую очередь, принимает заявки в работу и закрывает их. При запуске Compose автоматически создаёт таблицы для учётных записей, сеансов и заявок.

## Запуск через Docker Compose

Нужны Git, запущенный Docker с Compose v2 или новее (`docker compose version`) и свободный порт для приложения. По умолчанию используется `8000`.

```bash
git clone https://github.com/Ubuntu183/app-conf-project-dormito-repair.git
cd app-conf-project-dormito-repair
```

1. При первом запуске скопируйте `.env.example` в `.env`.

   Windows PowerShell

   ```powershell
   Copy-Item .env.example .env
   ```

   macOS и Linux

   ```bash
   cp .env.example .env
   ```

   Откройте `.env` и замените `changeme` своим паролем из латинских букв и цифр. Оставьте `APP_ENV=dev`. При занятом порту `8000` задайте `APP_PORT=8001` или выберите другой свободный порт. Используйте его во всех локальных адресах ниже. Compose формирует `DATABASE_URL` из пароля и внутреннего адреса базы. Одноимённые переменные текущей оболочки имеют приоритет над `.env`.

2. Соберите и запустите приложение и PostgreSQL одной командой.

   ```bash
   docker compose up --build
   ```

   При первом запуске Docker скачивает базовые образы и собирает приложение. Compose ждёт готовности PostgreSQL и завершения `migrate` с кодом `0`. Затем Uvicorn выводит `Application startup complete.`. Оставьте этот терминал открытым.

3. После запуска Uvicorn откройте [http://localhost:8000/health](http://localhost:8000/health). Во втором терминале выполните `curl.exe -i http://localhost:8000/health` (Windows) или `curl -i http://localhost:8000/health` (macOS и Linux). Ожидаются HTTP `200` и `{"status":"healthy","database":"ok"}`. По адресу [http://localhost:8000/ui/](http://localhost:8000/ui/) доступна страница входа. [GET /version](http://localhost:8000/version) возвращает `{"version":"0.3.1","team":"dormito-repair"}`.

Если `/health` вернул `503`, проверьте `docker compose ps -a` и `docker compose logs db migrate app`. Дождитесь готовности базы и повторите запрос. Если миграция завершилась с ошибкой, проверьте пароль в `.env`. Пароль существующего тома PostgreSQL должен совпадать с паролем при его создании.

Для проверки режима `prod` задайте `APP_ENV=prod` в локальном `.env` и повторите `docker compose up -d`. Маршруты `/docs`, `/redoc` и `/openapi.json` вернут HTTP `404`. Для возврата в `dev` восстановите `APP_ENV=dev` и повторите команду. В обоих режимах `/health` проверяет PostgreSQL.

Чтобы остановить стек, нажмите `Ctrl+C` в терминале с Compose или выполните `docker compose down`. Том PostgreSQL сохраняется. Для проверки старта с пустым томом используйте отдельный проект Compose, например `docker compose -p dormito-repair-test up --build -d`. `docker compose -p dormito-repair-test down -v` удаляет данные именно этого тестового проекта.

## Интерфейс в браузере

Подготовьте `.env` по инструкции выше и запустите приложение.

```bash
docker compose up --build -d
```

Откройте [http://localhost:8000/ui/](http://localhost:8000/ui/). При другом `APP_PORT` замените порт в адресе. Интерфейс доступен и в `dev`, и в `prod`.

- **Жилец** регистрируется на странице входа, создаёт заявки и видит их статусы в разделе «Мои заявки». Свою открытую заявку можно исправить или удалить после подтверждения.
- **Дежурный** входит с [учётной записью, созданной через CLI](#учётная-запись-дежурного). В очереди доступны фильтр по статусу и карточки заявок. В карточке дежурный сначала берёт заявку в работу, затем закрывает её.

## Развёртывание на сервере

Серверный стек в `deploy/compose.yaml` запускает готовый образ GHCR после публикации из `main`. Подготовьте `deploy/.env` и доверенный TLS-сертификат по [инструкции развёртывания](deploy/README.md) и выполните `sh deploy.sh sha-<полный SHA main>` из папки `deploy`. Там же приведены команды проверки, обновления и отката. [ADR 006](docs/adr/006-production-environment.md)

В публичное окно проверяйте [публичный `/health`](https://dormitorepair.duckdns.org:12001/health). Ожидаются HTTP `200` и `{"status":"healthy","database":"ok"}`. Где получить схему версии, описано в разделе [API](#api).

## Архитектурные решения (ADR)

| ADR | Решение | Статус |
| --- | --- | --- |
| [001](docs/adr/001-branching-strategy.md) | Trunk-Based Development и Squash в `main` | Принято |
| [002](docs/adr/002-dependency-manager.md) | Управление зависимостями через uv | Принято |
| [003](docs/adr/003-configuration.md) | Настройки из окружения и проверка при запуске | Принято |
| [004](docs/adr/004-ci-pipeline.md) | Обязательные проверки в GitHub Actions | Принято |
| [005](docs/adr/005-testing-and-build.md) | Тесты с PostgreSQL и проверка собранного образа | Принято |
| [006](docs/adr/006-production-environment.md) | Развёртывание готового образа по SSH и проверка через Nginx | Принято |

## Локальная разработка без Docker

PostgreSQL из Compose доступен только внутри его сети. Для запуска приложения вне Docker нужна отдельная доступная база PostgreSQL. Задайте её строку подключения в `DATABASE_URL` через окружение процесса или локальный `.env`. Значение из окружения процесса имеет приоритет. Необязательные параметры `APP_ENV`, `DB_CONNECT_TIMEOUT` и `LOG_LEVEL` по умолчанию равны `dev`, `3` секундам и `INFO`.

Установите Python 3.11 и uv. Из папки проекта выполните следующие команды.

```bash
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked uvicorn main:app
```

Без `DATABASE_URL` запуск завершается сообщением `DATABASE_URL: Field required`. Некорректная строка подключения тоже останавливает запуск, вывод содержит имя параметра и причину. После успешного старта `GET /health` отвечает `200` при доступной базе и `503` при отказе связи.

## Схема базы данных

Alembic и приложение используют один `DATABASE_URL`. Миграция `dce99e7bca41` создаёт таблицу `tickets`. Следующая ревизия `6e3bc41d8a20` добавляет `users`, `access_sessions` и поля заявки. У существующих заявок сохраняются номер и описание. Они получают статус `open`, а автор и место остаются пустыми.

Владелец сеанса и автор заявки связаны с таблицей `users`. При удалении пользователя его сеансы удаляются. Если у пользователя есть заявки, PostgreSQL запрещает его удаление.

В запущенном стеке проверьте ревизию и соответствие схемы моделям.

```bash
docker compose exec app alembic current
docker compose exec app alembic check
```

Ожидаются `6e3bc41d8a20 (head)` и `No new upgrade operations detected.`

## Проверки перед коммитом

Установите pre-commit вне окружения приложения и подключите его в каждом клоне.

```bash
uv tool install pre-commit
pre-commit install
pre-commit run --all-files
```

Для сканера секретов нужен запущенный Docker. Хук Gitleaks 8.28.0 проверяет изменения в индексе и скрывает найденные значения. Для проверки истории из корня репозитория используйте команду ниже. В PowerShell вместо `$(pwd)` укажите `${PWD}`.

```bash
docker run --rm -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo -v "$(pwd):/repo:ro" ghcr.io/gitleaks/gitleaks:v8.28.0 git /repo --log-opts="--all --diff-merges=first-parent" --redact=100 --no-banner
```

## Проверка собранного образа

В CI задание `build` загружает `image.tar` и запускает Compose с `--no-build`. Приложение и мигратор используют один образ. После успешной проверки в `main` этот же архив передаётся в `publish`.

Для локальной проверки нужны Docker Compose, Bash и Python 3.11 или новее. Запускайте сценарий на отдельной пустой базе. Он создаёт двух жильцов и дежурного с фиксированными адресами. Пример использует порт 18000 и удаляет временный том при выходе.

```bash
(
  set -e
  project="dormito-check-$(python -c 'import uuid; print(uuid.uuid4().hex)')"
  POSTGRES_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(16))')"
  export POSTGRES_PASSWORD APP_ENV=dev APP_PORT=18000
  trap 'docker compose -p "$project" down --volumes' EXIT
  docker compose -p "$project" build app
  docker compose -p "$project" up --no-build -d --wait --wait-timeout 180
  python tests/smoke_mvp.py http://127.0.0.1:18000 "$project"
)
```

Проверяются файлы `/ui/` в образе, обе роли, доступ к заявкам, исправление, смена статуса, удаление и выход. Сценарий одновременно запрашивает список 50 раз и карточку 50 раз. Ожидаются `100/100 HTTP 200` и сообщение `MVP smoke` об успешном завершении. Значение p95 в миллисекундах сравнивают с целью ТЗ (не более 500 мс) отдельно от результата CI.

## Предметная область

- **Основная сущность** — заявка на ремонт. В заявке указаны автор, место поломки, описание и статус.
- **Пользователи** — жители общежития подают заявки и отслеживают их статус, дежурные ведут очередь ремонта и обновляют статусы.

## Регистрация жильца

Отправьте JSON с полями `email` и `password` в `POST /auth/register`. Пароль должен содержать от 12 до 128 символов. Сервер назначает роль `resident` и хранит только хеш Argon2id. Передать роль в запросе нельзя.

Выполняйте примеры по порядку в одной сессии Bash. Нужны curl, Python 3.11+ с командой `python` и отдельный локальный стек с пустой базой. При другом порте измените `base_url`. Команда создаёт случайный пароль для тестовой учётной записи.

```bash
base_url=http://127.0.0.1:8000
password=$(python -c 'import secrets; print(secrets.token_urlsafe(24))')
curl -i "$base_url/auth/register" \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"Resident@example.com\",\"password\":\"$password\"}"
```

Пример ответа с кодом `201`. Номер присваивает база данных.

```json
{"id": 1, "email": "resident@example.com", "role": "resident"}
```

Регистр букв в email не влияет на уникальность. Если адрес занят, сервер вернёт `409`. При некорректном адресе, недопустимой длине пароля или лишних полях ответ `400` содержит список `errors` с именами полей и пояснениями. При внутренней ошибке клиент получает `500` без технических подробностей.

## Вход

В `POST /auth/login` передайте тот же email и пароль, что при регистрации. Успешный ответ содержит `access_token`, тип `bearer` и срок действия `expires_in` в секундах. Сеанс действует один час. В PostgreSQL хранится только отпечаток токена.

В той же оболочке Bash после регистрации сохраните токен в переменную. В Swagger UI для защищённых запросов нажмите **Authorize** и укажите значение `access_token`.

```bash
token=$(curl -fsS "$base_url/auth/login" \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"resident@example.com\",\"password\":\"$password\"}" \
  | python -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')
```

`GET /auth/me` с заголовком `Authorization: Bearer $token` возвращает `id` и `role` текущего пользователя. Без действующего токена сервер отвечает `401`.

## Создание заявки на ремонт

После входа жильца отправьте в `POST /tickets` место поломки (`location`, до 200 символов) и описание (`description`, до 2000 символов). Оба поля обязательны. Сервер удаляет пробелы по краям, определяет автора по токену и создаёт заявку со статусом `open`.

```bash
# Через stdin кириллица передаётся в UTF-8 в том числе в Git Bash для Windows.
details='{"location":" Комната 205 ","description":"Не работает розетка"}'
ticket=$(printf '%s' "$details" | curl -fsS "$base_url/tickets" \
  -H "Authorization: Bearer $token" -H 'Content-Type: application/json' --data-binary @-)
printf '%s\n' "$ticket"
# Номер берём из ответа, поскольку последовательность в базе может начинаться не с единицы.
ticket_id=$(printf '%s' "$ticket" | python -c 'import json, sys; print(json.load(sys.stdin.buffer)["id"])')
```

В Windows PowerShell подставьте токен жильца вместо `<токен>` и при необходимости исправьте порт.

```powershell
$headers = @{ Authorization = 'Bearer <токен>' }
$details = @{ location = 'Комната 205'; description = 'Не работает розетка' }
$body = [Text.Encoding]::UTF8.GetBytes(($details | ConvertTo-Json -Compress))
$ticket = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/tickets' `
  -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $body
$ticket.id
```

Пример ответа с кодом `201`. Поле `id` содержит номер заявки, а `author_id` совпадает с номером жильца из ответа при регистрации.

```json
{"id": 1, "author_id": 1, "location": "Комната 205", "description": "Не работает розетка", "status": "open"}
```

Пустое, пропущенное или слишком длинное поле даёт `400`. Лишние поля, включая `author_id` и `status`, тоже дают `400`. Без действующего токена сервер вернёт `401`, с токеном дежурного — `403`.

## Список и карточка заявки

Для просмотра используйте токен жильца и номер заявки из предыдущего шага.

```bash
curl -i "$base_url/tickets?status=open&page=1&page_size=20" \
  -H "Authorization: Bearer $token"
curl -i "$base_url/tickets/$ticket_id" \
  -H "Authorization: Bearer $token"
```

Оба запроса возвращают `200`. На чистой базе список содержит одну запись. Запрос по номеру возвращает саму карточку из `items`.

```json
{
  "items": [
    {"id": 1, "author_id": 1, "location": "Комната 205", "description": "Не работает розетка", "status": "open"}
  ],
  "page": 1,
  "page_size": 20,
  "total": 1
}
```

Жилец видит только свои заявки. Чужая и несуществующая карточки дают одинаковый ответ `404`. Дежурный видит все заявки, включая старые записи с `null` в полях `author_id` и `location`. Для обеих операций без действующего токена сервер возвращает `401`.

Список отсортирован по возрастанию `id`. В ответе `items` содержит заявки на текущей странице, `total` — число доступных заявок с учётом фильтра. За пределами списка `items` пуст, а `total` сохраняется.

| Параметр | Допустимые значения | По умолчанию |
|---|---|---|
| `page` | От 1 до 1 000 000 | 1 |
| `page_size` | От 1 до 100 | 20 |
| `status` | `open`, `in_progress`, `closed` | Все статусы |

Недопустимое значение параметра или номер заявки вне диапазона от 1 до 2 147 483 647 даёт `400`.

## Исправление и удаление заявки

Автор может исправить свою заявку в статусе `open`. В `PUT` передайте оба поля, даже если изменилось только одно. Ограничения длины те же, что при создании. При успехе сервер возвращает `200` и обновлённую карточку.

```bash
details='{"location":"Комната 206","description":"Сломан светильник"}'
printf '%s' "$details" | curl -i -X PUT "$base_url/tickets/$ticket_id" \
  -H "Authorization: Bearer $token" -H 'Content-Type: application/json' --data-binary @-
```

Для проверки удаления создайте вторую открытую заявку. Первая понадобится дежурному. При удалении сервер вернёт `204` без тела, а при чтении удалённой карточки — `404`.

```bash
duplicate='{"location":"Комната 206","description":"Дубликат заявки"}'
duplicate_id=$(printf '%s' "$duplicate" | curl -fsS "$base_url/tickets" \
  -H "Authorization: Bearer $token" -H 'Content-Type: application/json' --data-binary @- \
  | python -c 'import json, sys; print(json.load(sys.stdin.buffer)["id"])')
curl -i -X DELETE "$base_url/tickets/$duplicate_id" -H "Authorization: Bearer $token"
curl -i "$base_url/tickets/$duplicate_id" -H "Authorization: Bearer $token"
```

Без токена обе операции дают `401`. Дежурный при попытке изменить место или описание либо удалить заявку получит `403`, другой жилец — `404`. Если заявку уже приняли в работу или закрыли, автор получит `409`.

## Учётная запись дежурного

Администратор создаёт дежурного из терминала. Команда запрашивает пароль и его подтверждение без вывода на экран.

```bash
docker compose exec app python -m dormito.create_duty duty@example.com
```

При запуске без Docker выполните `uv run --locked python -m dormito.create_duty duty@example.com` после применения миграций. Для входа дежурного используется тот же маршрут `POST /auth/login`.

## Смена статуса дежурным

Введите пароль созданного дежурного. В переменной `duty_token` сохранится его токен. Проверьте, что исправленная заявка есть в очереди открытых заявок.

```bash
read -rsp 'Пароль дежурного: ' duty_password
printf '\n'
# Кодируем пароль как JSON, чтобы кавычки и обратные слеши не изменили запрос.
duty_token=$(printf '%s' "$duty_password" \
  | python -X utf8 -c 'import json, sys; print(json.dumps({"email": "duty@example.com", "password": sys.stdin.read()}))' \
  | curl -fsS "$base_url/auth/login" -H 'Content-Type: application/json' --data-binary @- \
  | python -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')
unset duty_password
curl -i "$base_url/tickets?status=open" -H "Authorization: Bearer $duty_token"
```

В `PUT /tickets/{ticket_id}` дежурный передаёт только поле `status`. Первый запрос принимает заявку в работу, второй закрывает её.

```bash
curl -i -X PUT "$base_url/tickets/$ticket_id" \
  -H "Authorization: Bearer $duty_token" -H 'Content-Type: application/json' \
  -d '{"status":"in_progress"}'
curl -i -X PUT "$base_url/tickets/$ticket_id" \
  -H "Authorization: Bearer $duty_token" -H 'Content-Type: application/json' \
  -d '{"status":"closed"}'
```

Оба запроса возвращают `200`. После второго в карточке указан статус `closed`.

```json
{"id": 1, "author_id": 1, "location": "Комната 206", "description": "Сломан светильник", "status": "closed"}
```

Допустимый порядок — `open` → `in_progress` → `closed`. При передаче текущего статуса сервер возвращает `200` и ту же карточку. Пропуск этапа или переход назад даёт `409`. Неизвестный статус и сочетание статуса с полями жильца дают `400`. Жилец при попытке сменить статус своей заявки получит `403`.

## Выход

Завершите оба сеанса. Каждый запрос отзывает только токен из его заголовка `Authorization`.

```bash
curl -i -X POST "$base_url/auth/logout" \
  -H "Authorization: Bearer $token"
curl -i -X POST "$base_url/auth/logout" \
  -H "Authorization: Bearer $duty_token"
unset password token duty_token
```

При выходе сервер возвращает `204` без тела. Остальные сеансы пользователя остаются действующими. Неверные данные входа, отсутствующий, отозванный или просроченный токен дают `401`.

## Примеры ошибок

Если в `POST /tickets` передать только `{"location":"Комната 205"}` с действующим токеном жильца, сервер вернёт `400` и укажет пропущенное поле.

```json
{
  "detail": "Проверьте данные запроса",
  "errors": [{"field": "body.description", "message": "Поле обязательно"}]
}
```

| Код | Ситуация | Ответ |
|---|---|---|
| `401` | Запрос списка после выхода | `{"detail":"Требуется действующий токен доступа"}` |
| `403` | Жилец меняет статус своей заявки | `{"detail":"Менять статус заявки может дежурный"}` |
| `404` | Жилец читает удалённую или чужую заявку | `{"detail":"Заявка не найдена"}` |
| `409` | Автор удаляет закрытую заявку | `{"detail":"Удалить можно только открытую заявку"}` |

## API

При локальном запуске с `APP_ENV=dev` доступны [Swagger UI](http://localhost:8000/docs), [ReDoc](http://localhost:8000/redoc) и [схема OpenAPI](http://localhost:8000/openapi.json). В `prod` эти три маршрута возвращают `404` по [ADR 006](docs/adr/006-production-environment.md#решение).

Чтобы получить схему опубликованной версии, откройте [CI](https://github.com/Ubuntu183/app-conf-project-dormito-repair/actions/workflows/ci.yml), выберите успешный прогон ветки `main` с нужным SHA и скачайте **Artifacts → openapi**. В архиве находится `openapi.json`. Срок хранения артефакта — 14 дней. После истечения срока запустите нужную версию локально в `dev` и откройте `/openapi.json`.

Для пробы используйте [пример создания заявки](#создание-заявки-на-ремонт). Примеры ответов с ошибками приведены [выше](#примеры-ошибок) и в схеме OpenAPI.

| Метод и путь | Ответ | Назначение |
|---|---|---|
| `GET /` | `{"message": "Hello World"}` | Проверка, что приложение отвечает |
| `GET /health` | `200` и `{"status":"healthy","database":"ok"}` при доступной БД, `503` при недоступной БД | Проверка подключения к PostgreSQL запросом `SELECT 1` |
| `GET /version` | `{"version": "0.3.1", "team": "dormito-repair"}` | Версия приложения и короткое имя команды |
| `GET /docs`, `GET /redoc`, `GET /openapi.json` | Документация и схема API в `dev`, HTTP `404` в `prod` | Автоматическая документация FastAPI |
| `POST /auth/register` | `201` с номером пользователя, email и ролью. Ошибки `400`, `409` | Зарегистрировать жильца |
| `POST /auth/login` | `200` с `access_token`, `token_type` и `expires_in: 3600`. Ошибки `400`, `401` | Войти по email и паролю |
| `GET /auth/me` | `200` с `id` и `role`. Ошибка `401` | Определить пользователя и роль по текущему сеансу |
| `POST /auth/logout` | `204` без тела. Ошибка `401` | Завершить текущий сеанс |
| `POST /tickets` | `201` с номером заявки, автором, местом, описанием и статусом `open`. Ошибки `400`, `401`, `403` | Создать заявку на ремонт от жильца |
| `GET /tickets` | `200` с полями `items`, `page`, `page_size`, `total`. Ошибки `400`, `401` | Получить страницу доступных заявок |
| `GET /tickets/{ticket_id}` | `200` с заявкой и её статусом. Ошибки `400`, `401`, `404` | Открыть карточку заявки |
| `PUT /tickets/{ticket_id}` | `200` с обновлённой заявкой. Ошибки `400`, `401`, `403`, `404`, `409` | Жилец исправляет место и описание открытой заявки, дежурный меняет статус |
| `DELETE /tickets/{ticket_id}` | `204` без тела. Ошибки `400`, `401`, `403`, `404`, `409` | Удалить свою открытую заявку |
