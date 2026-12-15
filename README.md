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

В MVP доступны регистрация, вход и работа с заявками по ролям жильца и дежурного.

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
- **Жилец** создаёт заявки, видит свои заявки и может исправить или удалить свою открытую заявку.
- **Дежурный** видит общую очередь и меняет статус по порядку `open` → `in_progress` → `closed`.

Записи из первой версии базы без автора и места поломки сохраняются при миграции. Дежурный видит их в очереди.

## Учётные записи

Жилец регистрируется через `POST /auth/register` по email. Пароль должен содержать от 12 до 128 символов. Для дежурного администратор создаёт учётную запись из терминала.

```bash
docker compose exec app python -m dormito.create_duty duty@example.com
```

При запуске без Docker используйте `uv run --locked python -m dormito.create_duty duty@example.com` после применения миграций. Команда запрашивает пароль в терминале.

После `POST /auth/login` используйте полученный токен в заголовке `Authorization: Bearer <токен>`. Токен действует один час. `POST /auth/logout` завершает текущий сеанс. В Swagger UI нажмите **Authorize** и вставьте значение `access_token`.

## API

| Метод и путь | Ответ | Назначение |
|---|---|---|
| `GET /` | `{"message": "Hello World"}` | Проверка, что приложение отвечает |
| `GET /health` | `200` и `{"status":"healthy","database":"ok"}` при доступной БД, `503` при недоступной БД | Проверка подключения к PostgreSQL запросом `SELECT 1` |
| `GET /version` | `{"version": "0.3.0", "team": "dormito-repair"}` | Версия приложения и короткое имя команды |
| `GET /docs`, `GET /redoc`, `GET /openapi.json` | Документация и схема API в `dev`, HTTP `404` в `prod` | Автоматическая документация FastAPI |
| `POST /auth/register` | `201`, номер пользователя, email и роль | Создать учётную запись жильца |
| `POST /auth/login` | `200`, `access_token` и срок действия в секундах | Войти по email и паролю |
| `POST /auth/logout` | `204` | Отозвать токен текущего сеанса |
| `POST /tickets` | `201`, карточка заявки | Создать заявку с полями `location` и `description` |
| `GET /tickets` | `200`, `items`, `page`, `page_size`, `total` | Получить список по возрастанию номера. Пример запроса — `/tickets?status=open&page=1&page_size=20` |
| `GET /tickets/{id}` | `200`, карточка заявки | Получить заявку по номеру |
| `PUT /tickets/{id}` | `200`, изменённая карточка | Жилец передаёт `location` и `description`, дежурный передаёт `status` |
| `DELETE /tickets/{id}` | `204` | Удалить свою открытую заявку |

Пример тела для создания заявки или исправления её описания.

```json
{
  "location": "Комната 205",
  "description": "Не работает розетка"
}
```

Пример тела, с которым дежурный берёт заявку в работу.

```json
{
  "status": "in_progress"
}
```

Ответ API с карточкой заявки.

```json
{
  "id": 1,
  "author_id": 7,
  "location": "Комната 205",
  "description": "Не работает розетка",
  "status": "in_progress"
}
```

Некорректные поля дают `400` с их именами и пояснениями. Запрос без действующего токена получает `401`. При недостаточных правах на действие возвращается `403`. При чтении или редактировании недоступной жильцу заявки возвращается `404`. Повторная регистрация email и конфликт со статусом заявки дают `409`.
