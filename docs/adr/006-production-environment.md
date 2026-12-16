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
