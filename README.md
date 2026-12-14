# DormitoRepair

DormitoRepair — приложение для заявок на ремонт в общежитии. Жители сообщают о поломках и отслеживают статус своих заявок. Дежурные ведут очередь заявок и отмечают ход ремонта.

## Команда

- Влад Грязных (@Vlad230103) — тимлид
- Артём Сароян (@Ubuntu183) — техлид и владелец репозитория
- Игорь Дерюгин (@IgrickI) — разработчик, мастер линий

## Стек технологий

- Python 3.11
- FastAPI
- PostgreSQL 16
- uv
- Docker
- GitHub Actions

## Статус

Проект в разработке.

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

   Откройте `.env` и замените `changeme` своим паролем из латинских букв и цифр. При занятом порту `8000` задайте `APP_PORT=8001` и используйте этот порт в адресах ниже. Задавайте `POSTGRES_PASSWORD` и `APP_PORT` только в `.env` для этого запуска. Одноимённые переменные из текущей оболочки имеют приоритет при подстановке.

2. Соберите и запустите приложение и PostgreSQL одной командой.

   ```bash
   docker compose up --build
   ```

3. После запуска Uvicorn откройте [http://localhost:8000/health](http://localhost:8000/health). Во втором терминале можно выполнить `curl.exe -i http://localhost:8000/health` (Windows) или `curl -i http://localhost:8000/health` (macOS и Linux). Ожидаются HTTP `200` и `{"status":"healthy","database":"ok"}`. Документация Swagger UI доступна по адресу [http://localhost:8000/docs](http://localhost:8000/docs).

Чтобы остановить стек, нажмите `Ctrl+C` в терминале с Compose или выполните `docker compose down`. Том PostgreSQL сохраняется. Команда `docker compose down -v` удаляет том проекта вместе с данными.

## Локальная разработка без Docker

Установите Python 3.11 и uv. Из папки проекта выполните следующие команды.

```bash
uv sync --locked
uv run --locked uvicorn main:app --reload
```

Без `DATABASE_URL` запрос на `http://localhost:8000/health` вернёт HTTP `503` и `{"status":"unhealthy","database":"DATABASE_URL is not set"}`. `GET /` отвечает HTTP `200`. Чтобы проверить соединение с PostgreSQL, задайте перед запуском `DATABASE_URL` со строкой подключения к доступной базе.

## Предметная область

- **Основная сущность** — заявка на ремонт. В заявке указаны автор, место поломки, описание и статус.
- **Пользователи** — жители общежития подают заявки и отслеживают их статус, дежурные ведут очередь ремонта и обновляют статусы.
- **Планируемые эндпоинты:**
  - `POST /tickets` — создать заявку на ремонт.
  - `GET /tickets` — получить список заявок с пагинацией и фильтром по статусу.
  - `GET /tickets/{id}` — получить заявку и её текущий статус.
  - `PUT /tickets/{id}` — обновить заявку, например отметить завершение ремонта.
  - `DELETE /tickets/{id}` — удалить ошибочно созданную заявку.

## API

| Метод и путь | Ответ | Назначение |
|---|---|---|
| `GET /` | `{"message": "Hello World"}` | Проверка, что приложение отвечает |
| `GET /health` | `200` и `{"status":"healthy","database":"ok"}` при доступной БД, `503` при недоступной БД или отсутствии `DATABASE_URL` | Проверка подключения к PostgreSQL запросом `SELECT 1` |
| `GET /version` | `{"version": "0.2.0", "team": "dormito-repair"}` | Версия приложения и короткое имя команды |
| `GET /docs` | Страница Swagger UI | Документация API, FastAPI генерирует её автоматически |
