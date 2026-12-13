# DormitoRepair

DormitoRepair — приложение для заявок на ремонт в общежитии. Жители сообщают о поломках и отслеживают статус своих заявок. Дежурные ведут очередь заявок и отмечают ход ремонта.

## Команда

- Влад Грязных (@Vlad230103) — тимлид
- Артём Сароян (@Ubuntu183) — техлид и владелец репозитория
- Игорь Дерюгин (@IgrickI) — разработчик, мастер линий

## Стек технологий

- Python 3.11
- FastAPI
- PostgreSQL
- Docker
- GitHub Actions

## Статус

Проект в разработке.

## Установка и запуск

Для локального запуска нужны Git и Python 3.11 или новее. Скачайте репозиторий и перейдите в папку проекта.

```bash
git clone https://github.com/Ubuntu183/app-conf-project-dormito-repair.git
cd app-conf-project-dormito-repair
```

### Windows (PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### macOS и Linux

```bash
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Оставьте сервер запущенным и откройте в браузере `http://127.0.0.1:8000/health`. Приложение должно вернуть `{"status":"healthy"}`. Документация Swagger UI доступна по адресу `http://127.0.0.1:8000/docs`.

Чтобы остановить сервер, нажмите `Ctrl+C` в терминале с Uvicorn.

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
| `GET /health` | `{"status": "healthy"}` | Health-check: приложение живо |
| `GET /version` | `{"version": "0.2.0", "team": "dormito-repair"}` | Версия приложения и короткое имя команды |
| `GET /docs` | Страница Swagger UI | Документация API, FastAPI генерирует её автоматически |
