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

## Статус

Жилец может зарегистрироваться, войти, создать заявку и посмотреть свои заявки. Дежурному доступна общая очередь. При запуске Compose автоматически создаёт таблицы для учётных записей, сеансов и заявок.

## Запуск через Docker Compose

Нужны запущенный Docker с Compose v2 или новее (`docker compose version`) и свободный порт `8000`. Скачайте репозиторий и перейдите в папку проекта.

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

   Откройте `.env` и замените `changeme` своим паролем из латинских букв и цифр. При занятом порту `8000` задайте `APP_PORT=8001` и используйте этот порт в адресах ниже. Compose формирует `DATABASE_URL` для приложения из пароля и внутреннего адреса базы. Одноимённые переменные из текущей оболочки имеют приоритет над `.env`.

2. Соберите и запустите приложение и PostgreSQL одной командой.

   ```bash
   docker compose up --build
   ```

   Compose ждёт готовности PostgreSQL, запускает сервис `migrate` и затем поднимает приложение. При повторном запуске Alembic применяет только новые миграции. Журнал миграций доступен через `docker compose logs migrate`.

3. После запуска Uvicorn откройте [http://localhost:8000/health](http://localhost:8000/health). Во втором терминале можно выполнить `curl.exe -i http://localhost:8000/health` (Windows) или `curl -i http://localhost:8000/health` (macOS и Linux). Ожидаются HTTP `200` и `{"status":"healthy","database":"ok"}`. Документация Swagger UI доступна по адресу [http://localhost:8000/docs](http://localhost:8000/docs).

Для проверки режима `prod` задайте `APP_ENV=prod` в локальном `.env` и повторите `docker compose up -d`. Маршруты `/docs`, `/redoc` и `/openapi.json` вернут HTTP `404`. Для возврата в `dev` восстановите `APP_ENV=dev` и повторите команду. В обоих режимах `/health` проверяет PostgreSQL.

Чтобы остановить стек, нажмите `Ctrl+C` в терминале с Compose или выполните `docker compose down`. Том PostgreSQL сохраняется. Для проверки старта с пустым томом используйте отдельный проект Compose, например `docker compose -p dormito-repair-test up --build -d`. `docker compose -p dormito-repair-test down -v` удаляет данные именно этого тестового проекта.

## Локальная разработка без Docker

PostgreSQL из Compose доступен только внутри его сети. Для запуска приложения вне Docker нужна отдельная доступная база PostgreSQL. Задайте её строку подключения в `DATABASE_URL` через окружение процесса или локальный `.env`. Значение из окружения процесса имеет приоритет. Необязательные параметры `APP_ENV` и `DB_CONNECT_TIMEOUT` по умолчанию равны `dev` и `3` секундам.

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

## Предметная область

- **Основная сущность** — заявка на ремонт. В заявке указаны автор, место поломки, описание и статус.
- **Пользователи** — жители общежития подают заявки и отслеживают их статус, дежурные ведут очередь ремонта и обновляют статусы.
- **Планируемые эндпоинты:**
  - `PUT /tickets/{id}` — обновить заявку, например отметить завершение ремонта.
  - `DELETE /tickets/{id}` — удалить ошибочно созданную заявку.

## Регистрация жильца

Отправьте JSON с полями `email` и `password` в `POST /auth/register`. Пароль должен содержать от 12 до 128 символов. Сервер назначает роль `resident` и хранит только хеш Argon2id. Передать роль в запросе нельзя.

Пример в Bash для локального стека на порту 8000. Команда создаёт случайный пароль для тестовой учётной записи.

```bash
password=$(python -c 'import secrets; print(secrets.token_urlsafe(24))')
curl -i http://127.0.0.1:8000/auth/register \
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
token=$(curl -fsS http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"resident@example.com\",\"password\":\"$password\"}" \
  | python -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')
```

## Создание заявки на ремонт

После входа жильца отправьте в `POST /tickets` место поломки (`location`, до 200 символов) и описание (`description`, до 2000 символов). Оба поля обязательны. Сервер удаляет пробелы по краям, определяет автора по токену и создаёт заявку со статусом `open`.

```bash
curl -i http://127.0.0.1:8000/tickets \
  -H "Authorization: Bearer $token" \
  -H 'Content-Type: application/json' \
  -d '{"location":" Комната 205 ","description":"Не работает розетка"}'
```

Пример ответа с кодом `201`. Поле `id` содержит номер заявки, а `author_id` совпадает с номером жильца из ответа при регистрации.

```json
{"id": 1, "author_id": 1, "location": "Комната 205", "description": "Не работает розетка", "status": "open"}
```

Пустое, пропущенное или слишком длинное поле даёт `400`. Лишние поля, включая `author_id` и `status`, тоже дают `400`. Без действующего токена сервер вернёт `401`, с токеном дежурного — `403`.

## Список и карточка заявки

Для просмотра используйте токен из примера входа. В переменную `ticket_id` запишите номер из ответа на создание заявки.

```bash
ticket_id=1
curl -i 'http://127.0.0.1:8000/tickets?status=open&page=1&page_size=20' \
  -H "Authorization: Bearer $token"
curl -i "http://127.0.0.1:8000/tickets/$ticket_id" \
  -H "Authorization: Bearer $token"
```

Жилец видит только свои заявки. Чужая и несуществующая карточки дают одинаковый ответ `404`. Дежурный видит все заявки, включая старые записи с `null` в полях `author_id` и `location`. Для обеих операций без действующего токена сервер возвращает `401`.

Список отсортирован по возрастанию `id`. В ответе `items` содержит заявки на текущей странице, `total` — число доступных заявок с учётом фильтра. За пределами списка `items` пуст, а `total` сохраняется.

| Параметр | Допустимые значения | По умолчанию |
|---|---|---|
| `page` | От 1 до 1 000 000 | 1 |
| `page_size` | От 1 до 100 | 20 |
| `status` | `open`, `in_progress`, `closed` | Все статусы |

Недопустимое значение параметра или номер заявки вне диапазона от 1 до 2 147 483 647 даёт `400`.

## Выход

Чтобы завершить текущий сеанс, передайте токен в заголовке `Authorization`.

```bash
curl -i -X POST http://127.0.0.1:8000/auth/logout \
  -H "Authorization: Bearer $token"
unset token
```

При выходе сервер возвращает `204` без тела. Остальные сеансы пользователя остаются действующими. Неверные данные входа, отсутствующий, отозванный или просроченный токен дают `401`.

## Учётная запись дежурного

Администратор создаёт дежурного из терминала. Команда запрашивает пароль и его подтверждение без вывода на экран.

```bash
docker compose exec app python -m dormito.create_duty duty@example.com
```

При запуске без Docker выполните `uv run --locked python -m dormito.create_duty duty@example.com` после применения миграций. Для входа дежурного используется тот же маршрут `POST /auth/login`.

## API

| Метод и путь | Ответ | Назначение |
|---|---|---|
| `GET /` | `{"message": "Hello World"}` | Проверка, что приложение отвечает |
| `GET /health` | `200` и `{"status":"healthy","database":"ok"}` при доступной БД, `503` при недоступной БД | Проверка подключения к PostgreSQL запросом `SELECT 1` |
| `GET /version` | `{"version": "0.2.0", "team": "dormito-repair"}` | Версия приложения и короткое имя команды |
| `GET /docs`, `GET /redoc`, `GET /openapi.json` | Документация и схема API в `dev`, HTTP `404` в `prod` | Автоматическая документация FastAPI |
| `POST /auth/register` | `201`, номер пользователя, email и роль | Зарегистрировать жильца |
| `POST /auth/login` | `200`, `access_token`, `token_type` и `expires_in: 3600` | Войти по email и паролю |
| `POST /auth/logout` | `204`, пустой ответ | Завершить текущий сеанс |
| `POST /tickets` | `201`, номер заявки, автор, место, описание и статус `open` | Создать заявку на ремонт от жильца |
| `GET /tickets` | `200`, поля `items`, `page`, `page_size`, `total` | Получить страницу доступных заявок |
| `GET /tickets/{ticket_id}` | `200`, заявка с текущим статусом | Открыть карточку заявки |
