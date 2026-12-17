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

   Заполните переменные по таблице ниже. Смену привязки прокси выполняйте отдельной операцией после согласования окна и проверки владельца порта. Обычный деплой использует привязку из `.env`.
4. До публикации выпустите сертификат для домена через DNS-01 на рабочей станции. Положите цепочку и ключ в `deploy/tls/fullchain.pem` и `deploy/tls/privkey.pem` через проверенный SSH. Права каталога `700`, ключа `600`. Токен DNS хранится у владельца аккаунта на рабочей станции. Проверяйте срок через `openssl x509 -in tls/fullchain.pem -noout -issuer -enddate -ext subjectAltName`. Для продления замените оба PEM-файла и после `nginx -t` загрузите их через `nginx -s reload` в контейнере своего `proxy`.

### Переменные `deploy/.env`

| Переменная | Значение и источник | Кто задаёт |
| --- | --- | --- |
| `DOMAIN` | Выделенное имя `dormitorepair.duckdns.org` без схемы и порта. Оно должно совпадать с именем в сертификате | Владелец ВМ по данным владельца DNS |
| `PUBLIC_PORT` | `12001`, внешний порт согласованной точки входа | Владелец ВМ |
| `PROXY_BIND` | `127.0.0.1:18443` для закрытого стенда. Публичную привязку определяет согласованное окно | Владелец ВМ |
| `APP_TAG` | `sha-<полный SHA>` из успешного `publish` на `main`. После установки скрипт записывает проверенный тег | Оператор при первой установке, далее `deploy.sh` |
| `APP_PREVIOUS_TAG` | Предыдущий успешный тег. Появляется в файле при смене тега | `deploy.sh` |
| `APP_ENV` | `prod` из `.env.example`. Swagger UI, ReDoc и схема закрыты по [ADR 006](../docs/adr/006-production-environment.md#решение) | Оператор |
| `LOG_LEVEL` | `INFO` из `.env.example`. Допустимы также `DEBUG`, `WARNING`, `ERROR` | Оператор |
| `POSTGRES_PASSWORD` | Для нового тома значение `openssl rand -hex 24`. Для существующего тома нужен пароль, с которым создана база | Владелец ВМ |

## Установка и обновление

Слияние в `main` запускает CI. Успешный джоб `publish` публикует образ. После публикации оператор обновляет клон на ВМ и запускает установку по SSH. Возьмите полный SHA коммита в `main` из успешного прогона и подставьте его в команду.

```bash
cd "$HOME/dormitorepair" &&
  git pull --ff-only origin main &&
  cd deploy &&
  sh deploy.sh sha-<полный SHA>
```

Скрипт скачивает готовый образ, сверяет digest, применяет миграции отдельным контейнером и завершает обновление после HTTP `200` по доверенному HTTPS через локальный прокси. Код выхода показывает результат установки.

- Код `0` и строка `Стало:` подтверждают запуск тега через Nginx.
- Код `2` означает неверный формат тега.
- Любой другой ненулевой код означает, что выпуск требует проверки. Последний подтверждённый тег остаётся в `APP_TAG`. Если новый контейнер успел запуститься, сверьте его образ и схему перед повтором команды.

## Проверка установки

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
docker -H unix:///var/run/docker.sock inspect --format '{{.Config.Image}}' "$(dormito_compose ps -q app)"
dormito_compose exec -T app alembic current
dormito_compose exec -T proxy nginx -t
domain=$(sed -n 's/^DOMAIN=//p' "$deploy_dir/.env")
port=$(sed -n 's/^PUBLIC_PORT=//p' "$deploy_dir/.env")
local_port=$(sed -n 's/^PROXY_BIND=.*://p' "$deploy_dir/.env")
curl -fsS --connect-to "$domain:$port:127.0.0.1:$local_port" "https://$domain:$port/health"
curl -sSI --connect-to "$domain:$port:127.0.0.1:$local_port" "http://$domain:$port/health"
```

Тег контейнера должен совпадать с тегом из `publish` и строки `Стало:`. Ожидаются `6e3bc41d8a20 (head)`, HTTP `200` с `{"status":"healthy","database":"ok"}` и `308` с `Location` на HTTPS того же имени и порта. В публичное окно выполните запрос из внешней сети по обычному DNS.

```bash
curl -fsSi https://dormitorepair.duckdns.org:12001/health
```

Внешняя проверка должна вернуть HTTP `200` и `database=ok` с проверкой TLS. `/version` показывает версию приложения. В `prod` `/docs`, `/redoc` и `/openapi.json` возвращают `404`.

За пределами согласованного окна убедитесь, что команда `dormito_compose port proxy 443` показывает только loopback, если стенд работает. Проверку внешних портов проводите только для ресурсов, выделенных DormitoRepair.

## Журналы и откат

В публичное окно из внешней сети отправьте запрос к `/health` с `X-Request-ID`. Выберите уникальный ID для своего запроса. Ответ возвращает тот же заголовок.

```bash
curl -fsSi -H 'X-Request-ID: p8-check-1' https://dormitorepair.duckdns.org:12001/health
```

На ВМ найдите запись с тем же ID. Успешному запросу соответствует событие `request finished` с `status_code: 200`.

```bash
dormito_compose logs --no-log-prefix --tail=100 app
dormito_compose logs --no-log-prefix --tail=100 app | grep -F '"request_id": "p8-check-1"'
```

Журнал Docker `local` ротируется до пяти файлов по 10 МБ на контейнер. Приложение также пишет JSON в именованный том `dormitorepair_app_logs`. Там сохраняется текущий `/app/logs/requests.jsonl` и до четырёх архивов по 10 МиБ. Старые записи хранятся до вытеснения ротацией и доступны после пересоздания приложения.

```bash
dormito_compose exec -T app sh -c 'grep -F "\"request_id\": \"p8-check-1\"" /app/logs/requests.jsonl*'
```

Docker перезапускает `app`, `db` и `proxy` после завершения процесса. При `unhealthy` проверяйте `/health` и логи.

Перед новым обновлением сохраните текущий рабочий `APP_TAG`. После смены тега он будет в `APP_PREVIOUS_TAG`. Показать только теги можно командой `grep -E '^APP_(TAG|PREVIOUS_TAG)=' .env` из `deploy`. Сверьте выбранный тег с успешным `publish` и убедитесь, что образ совместим с текущей схемой БД. Для восстановления используйте `sh deploy.sh sha-<совместимый предыдущий SHA>` и повторите проверку установки. При ошибке миграции сначала просмотрите `dormito_compose logs migrate`. Откат образа выполняется без понижения ревизии Alembic. [Результаты проверки отката](../docs/adr/006-production-environment.md#откат-и-восстановление-по-п-56)
