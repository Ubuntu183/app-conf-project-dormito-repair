# ADR 006: Продакшн-окружение: деплой и наблюдаемость

## Приложение А. Схема продакшн-окружения

Источник для локального стека — `compose.yaml`, ADR 003 и `main` на `59d8c76`. Владелец ВМ — `IgrickI`.

```mermaid
flowchart LR
    client([Пользователь]) -->|HTTPS 12001 или HTTP с редиректом 308| entry[Публичная точка входа в согласованное окно]
    main[Защищённая main] --> publish[CI publish]
    publish --> registry[(GHCR sha-полный SHA)]
    owner[Ответственный за развёртывание] -->|SSH, sh deploy.sh| rollout
    registry --> rollout
    subgraph vm[ВМ команды]
        rollout[Установка готового образа]
        env[deploy/.env с правами 600]
        loopback[Репетиция на 127.0.0.1:18443]
        subgraph edge[Сеть прокси]
            proxy[Nginx 443, окончание TLS] -->|HTTP app:8000| app[FastAPI app]
        end
        subgraph backend[Внутренняя сеть PostgreSQL]
            db[(PostgreSQL 16, db:5432)]
            migrate[Alembic upgrade head]
            migrate --> db
        end
        app -->|SELECT 1 и запросы приложения| db
        rollout --> migrate
        rollout --> app
        env --> rollout
        loopback --> proxy
        app -->|JSON stdout| logs[(Docker local, ротация)]
    end
    entry -->|ВМ 8000 → proxy 443| proxy
```

| Что | Сейчас в локальном Compose | Будет на сервере | Почему |
| --- | --- | --- | --- |
| Порт `app` | Опубликован, по умолчанию `8000:8000` | Docker-сеть, `app:8000` | Снаружи запросы принимает только Nginx |
| Порт `db` | Без публикации | Внутренняя сеть, `db:5432` | База доступна приложению и мигратору |
| Порт прокси | Прокси отсутствует | Loopback `18443` на репетиции или ВМ `8000` в окно. Снаружи `12001`, в контейнере `443` | Одно правило публикации в Compose |
| Конфигурация и секреты | Локальный `.env`, значения задаёт разработчик | `deploy/.env` с правами `600`, задаёт владелец стенда. Сертификат и ключ отдельно, подключаются на чтение | ADR 003, разделение кода и конфигурации |
| Источник образа | Локальная сборка | Публичный GHCR, `sha-<полный SHA main>` | Один образ для `app` и `migrate`, проверка digest по публикации |
| Перезапуск и готовность | У `db` есть `pg_isready`, у `app` есть `/health` из Dockerfile. Все сервисы с политикой по умолчанию | `unless-stopped` у `db`, `app` и `proxy`, отдельные проверки БД и приложения. `migrate` завершается с кодом 0 | Alembic до старта приложения. Оператор проверяет `unhealthy` |
| Логи | Текстовые сообщения Uvicorn и обработчиков | JSON stdout, Docker `local`, просмотр через `docker compose logs app` с параметрами проекта | Поиск запроса по `request_id`, ограничение диска |
| Деплой | `docker compose up --build` разработчиком | `sh deploy.sh sha-<SHA>` после `publish` по SSH | Управляемое обновление на общей ВМ |

## Приложение Б. Карта DoD 5–6

`dormito_compose` вызывает Docker с явными файлом стека, файлом окружения и именем проекта. `$BASE` — `https://<домен>:12001`. Для закрытой репетиции `curl --connect-to` направляет запрос с этим же именем к loopback.

| № | Пункт DoD | Роль | Решение | Инструмент или способ | Как проверим на практике №7 |
| --- | --- | --- | --- | --- | --- |
| 5.1 | Приложение развёрнуто на сервере | Поставка | 2, 4 | Изолированный Compose и готовый образ из GHCR | `dormito_compose ps -a` → `app` и `db` healthy, `proxy` running, `migrate` exited (0). `curl -fsS "$BASE/version"` → версия из `pyproject.toml` доставленной сборки |
| 5.2 | Доступен публичный URL | Сеть | 1, 2 | DuckDNS и шлюз с портом `12001` | С ноутбука `nslookup <домен>` → IPv4 точки входа. `curl -fsS "$BASE/health"` → JSON `healthy` и `ok` через обычный DNS |
| 5.3 | Настроен reverse-proxy | Сеть | 1 | Nginx отдельным сервисом | `dormito_compose exec -T proxy nginx -t` → проверка успешна. `curl -I http://<домен>:12001/health` → `308` и `Location: https://<домен>:12001/health` |
| 5.4 | Настроен доверенный HTTPS | Сеть | 1 | Let's Encrypt через DNS-01 | `curl -fsS "$BASE/health"` → `200` с проверкой цепочки и имени. `openssl s_client -verify_return_error -verify_hostname <домен> -servername <домен> -connect <домен>:12001 </dev/null` → `Verify return code: 0 (ok)` |
| 5.5 | Переменные заданы на сервере | Поставка | 3 | Игнорируемый `deploy/.env` вне образа | `stat -c '%a' deploy/.env` → `600`. `git ls-files deploy/.env` → пусто. `dormito_compose exec -T app printenv APP_ENV LOG_LEVEL` → `prod` и `INFO` |
| 5.6 | Скрипт автоматического деплоя | Поставка | 4, 5 | `deploy.sh`, полный SHA, проверка и загрузка перед обновлением | `sh deploy.sh sha-<SHA>` → код `0` после TLS `/health`, `sh deploy.sh latest` → код `2` до изменений |
| 5.7 | Автоматический перезапуск при падении | Наблюдаемость | 6 | Политика Docker `unless-stopped` | `docker inspect --format '{{.RestartCount}}' "$(dormito_compose ps -q app)"` до и после завершения PID 1 нашего `app` → счётчик увеличился, `/health` снова `200` |
| 6.1 | Структурированное логирование | Наблюдаемость | 7 | structlog, JSON | `dormito_compose logs --no-log-prefix app` → отдельные JSON-записи приложения, `request finished` у HTTP-запроса |
| 6.2 | Время, уровень, Request ID и контекст | Наблюдаемость | 7 | Middleware и ID авторизованного пользователя | `curl -i -H 'X-Request-ID: p7-check-1' "$BASE/health"` → тот же заголовок. В записи по `p7-check-1` есть `timestamp`, `level`, `method`, `path`, `status_code`. У запроса с сессией `user_id` совпадает с ID учётной записи |
| 6.3 | `/health` проверяет базу | Наблюдаемость | 6 | `SELECT 1` через psycopg | `curl -fsS "$BASE/health"` → `200`, `{"status":"healthy","database":"ok"}`. На отдельном тестовом стеке без доступной БД `curl -i /health` → `503` |
| 6.4 | Запись логов на диск | Наблюдаемость | 7 | Драйвер Docker `local` с ротацией | `docker inspect --format '{{.HostConfig.LogConfig.Type}} {{index .HostConfig.LogConfig.Config "max-file"}} {{index .HostConfig.LogConfig.Config "max-size"}}' "$(dormito_compose ps -q app)"` → `local 5 10m` |
| 6.5 | Базовый мониторинг | Наблюдаемость | 6, 7 | Статус стека и поиск лога | `dormito_compose ps` и `dormito_compose logs --no-log-prefix --tail=100 app \| grep -F '"request_id": "p7-check-1"'` → статус сервисов и запись о сделанном запросе |
| — | OpenAPI | Сеть | 8 | В `prod` документация закрыта, CI публикует схему | `curl -sS -o /dev/null -w '%{http_code}' "$BASE/docs"` → `404`, аналогично для `/redoc` и `/openapi.json`. Артефакт `openapi` содержит схему с маршрутами |
