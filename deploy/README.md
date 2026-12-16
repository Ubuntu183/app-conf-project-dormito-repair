# Стенд DormitoRepair

Владелец ВМ — `IgrickI`. На сервере нужны Docker Engine с Compose v2 или новее, Git, curl, OpenSSL и `flock`. Для публикации согласуйте доступ к выделенному порту `12001` и срок его освобождения. Для репетиции используйте loopback. У `app`, `migrate` и `db` опубликованных портов нет.

## Подготовка

1. Проверьте отпечаток SSH-хоста по записи владельца ВМ. В домашнем каталоге создайте отдельный клон, если его ещё нет. Для существующего клона убедитесь, что `origin` совпадает, а рабочее дерево чистое.

   ```bash
   git clone https://github.com/Ubuntu183/app-conf-project-dormito-repair.git "$HOME/dormitorepair"
   cd "$HOME/dormitorepair"
   git fetch --prune origin
   git switch main
   git pull --ff-only origin main
   git rev-parse origin/main
   ```

2. В [Actions](https://github.com/Ubuntu183/app-conf-project-dormito-repair/actions/workflows/ci.yml) найдите успешный `publish` для нужного SHA `main`. В журнале `Tag and push` сверяйте тег `sha-<полный SHA>` и `sha256` с выводом `docker buildx imagetools inspect ghcr.io/ubuntu183/app-conf-project-dormito-repair:sha-<полный SHA>`. Выберите образ для архитектуры ВМ.
3. В `deploy` создайте `.env` один раз с правами `600`. Для PostgreSQL сгенерируйте собственное 48-символьное значение командой `openssl rand -hex 24`, введите его в `.env` и сохраните при следующих обновлениях. Для существующей базы Compose пароль должен соответствовать инициализированному тому.

   ```bash
   cd "$HOME/dormitorepair/deploy"
   if [ ! -e .env ]; then install -m 600 .env.example .env; fi
   ```

   Впишите `DOMAIN` без схемы и порта, `APP_TAG` проверенного образа и `POSTGRES_PASSWORD`. Проверьте `APP_ENV=prod`, `LOG_LEVEL=INFO`, `PUBLIC_PORT=12001`, `PROXY_BIND=127.0.0.1:18443`. Смену привязки на согласованный порт ВМ выполняйте отдельной операцией после проверки владельца порта. Обычный деплой сохраняет привязку из `.env`.
4. До публикации выпустите сертификат для домена через DNS-01 на рабочей станции. Положите цепочку и ключ в `deploy/tls/fullchain.pem` и `deploy/tls/privkey.pem` через проверенный SSH. Права каталога `700`, ключа `600`. Токен DNS хранится у владельца аккаунта на рабочей станции. Проверяйте срок через `openssl x509 -in tls/fullchain.pem -noout -issuer -enddate -ext subjectAltName`. Для продления замените оба PEM-файла и после `nginx -t` загрузите их через `nginx -s reload` в контейнере своего `proxy`.

## Установка и проверка

Из директории `deploy` запустите `sh deploy.sh sha-<полный SHA>`. Скрипт скачивает готовый образ, проверяет его digest, применяет миграции отдельным контейнером и завершает обновление после HTTP `200` по доверенному HTTPS. Код выхода показывает результат установки.

- Код `0` и строка `Стало:` подтверждают запуск тега через Nginx.
- Код `2` означает неверный формат тега.
- Любой другой ненулевой код означает, что выпуск требует проверки. Последний подтверждённый тег остаётся в `APP_TAG`. Если новый контейнер успел запуститься, сверьте его образ и схему перед повтором команды.

На ВМ используйте следующую функцию для диагностики. Все команды относятся к одному Compose-проекту.

```bash
deploy_dir="$HOME/dormitorepair/deploy"
dormito_compose() {
  docker -H unix:///var/run/docker.sock compose -p dormitorepair \
    --project-directory "$deploy_dir" --env-file "$deploy_dir/.env" \
    -f "$deploy_dir/compose.yaml" "$@"
}

dormito_compose config --quiet
dormito_compose ps -a
dormito_compose exec -T app alembic current
dormito_compose exec -T proxy nginx -t
domain=$(sed -n 's/^DOMAIN=//p' "$deploy_dir/.env")
port=$(sed -n 's/^PUBLIC_PORT=//p' "$deploy_dir/.env")
local_port=$(sed -n 's/^PROXY_BIND=.*://p' "$deploy_dir/.env")
curl -fsS --connect-to "$domain:$port:127.0.0.1:$local_port" "https://$domain:$port/health"
curl -sSI --connect-to "$domain:$port:127.0.0.1:$local_port" "http://$domain:$port/health"
```

Ожидаются `6e3bc41d8a20 (head)`, HTTP `200` с `{"status":"healthy","database":"ok"}` и `308` с `Location` на HTTPS того же имени и порта. В публичное окно повторите `curl` с другой машины по обычному DNS. `/version` показывает версию приложения. В `prod` `/docs`, `/redoc` и `/openapi.json` возвращают `404`.

За пределами согласованного окна убедитесь, что команда `dormito_compose port proxy 443` показывает только loopback, если стенд работает. Проверку внешних портов проводите только для ресурсов, выделенных DormitoRepair.

## Журналы и откат

Отправьте запрос с `X-Request-ID` на `/health` и сопоставьте ответ с JSON-событием. Уровень `LOG_LEVEL` принимает `DEBUG`, `INFO`, `WARNING` или `ERROR`. Для просмотра последних событий на ВМ:

```bash
dormito_compose logs --no-log-prefix --tail=100 app
dormito_compose logs --no-log-prefix --tail=100 app | grep -F '"request_id": "p7-check-1"'
```

Журнал Docker `local` ротируется до пяти файлов по 10 МБ на контейнер. Приложение также пишет JSON в именованный том `dormitorepair_app_logs`. Там сохраняется текущий `/app/logs/requests.jsonl` и до четырёх архивов по 10 МиБ. Старые записи хранятся до вытеснения ротацией и доступны после пересоздания приложения.

```bash
dormito_compose exec -T app sh -c 'grep -F "\"request_id\": \"p7-check-1\"" /app/logs/requests.jsonl*'
```

Docker перезапускает `app`, `db` и `proxy` после завершения процесса. При `unhealthy` проверяйте `/health` и логи.

Перед обновлением сверьте совместимость предыдущего образа со схемой БД. Для восстановления используйте `sh deploy.sh sha-<совместимый предыдущий SHA>`. Успешный деплой записывает предыдущий тег в `APP_PREVIOUS_TAG`, а текущий в `APP_TAG`. При ошибке миграции сначала просмотрите `dormito_compose logs migrate`. Откат образа выполняется без понижения ревизии Alembic.
