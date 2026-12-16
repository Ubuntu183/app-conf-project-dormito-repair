#!/bin/sh
set -eu
umask 077

fail() { printf '%s\n' "$1" >&2; exit 1; }
valid_tag() { printf '%s\n' "$1" | grep -Eq '^sha-[0-9a-f]{40}$'; }

if [ "$#" -ne 1 ] || ! valid_tag "$1"; then
    printf '%s\n' 'Использование: sh deploy.sh sha-<40 символов SHA из main>' >&2
    exit 2
fi
target_tag=$1

deploy_dir=$(CDPATH='' cd -P -- "$(dirname -- "$0")" && pwd)
repo_dir=$(dirname -- "$deploy_dir")
env_file="$deploy_dir/.env"
compose_file="$deploy_dir/compose.yaml"
lock_file="$deploy_dir/.deploy.lock"
expected_origin=https://github.com/Ubuntu183/app-conf-project-dormito-repair.git
registry_repo=ghcr.io/ubuntu183/app-conf-project-dormito-repair

[ "$repo_dir" = "$(realpath -e "$HOME")/dormitorepair" ] || fail 'Запустите скрипт из выделенного клона DormitoRepair.'
[ "$(git -C "$repo_dir" remote get-url origin)" = "$expected_origin" ] || fail 'Origin клона не совпадает с репозиторием DormitoRepair.'
git -C "$repo_dir" merge-base --is-ancestor "${target_tag#sha-}" refs/remotes/origin/main 2>/dev/null ||
    fail 'Тег должен указывать на коммит origin/main. Сначала выполните git fetch origin.'

for path in "$env_file" "$compose_file" "$deploy_dir/nginx.conf.template" "$deploy_dir/tls/fullchain.pem" "$deploy_dir/tls/privkey.pem"; do
    [ -f "$path" ] && [ "$(realpath -e "$path")" = "$path" ] || fail 'Нужен обычный файл внутри каталога deploy.'
done
[ "$(stat -c '%a:%u' "$env_file")" = "600:$(id -u)" ] || fail 'Файл deploy/.env должен принадлежать оператору и иметь права 600.'
[ ! -L "$lock_file" ] || fail 'Файл блокировки оказался символической ссылкой.'

exec 9>"$lock_file"
flock -n 9 || fail 'Другой процесс уже развёртывает DormitoRepair.'

# Compose получает значения из файла. Оболочка не исполняет содержимое .env.
awk -F= '
    /^[[:space:]]*(#|$)/ { next }
    !/^[A-Z_]+=[^[:space:]]+$/ { exit 1 }
    $1 !~ /^(APP_TAG|APP_PREVIOUS_TAG|APP_ENV|DOMAIN|PUBLIC_PORT|PROXY_BIND|LOG_LEVEL|POSTGRES_PASSWORD)$/ { exit 1 }
    seen[$1]++ { exit 1 }
' "$env_file" || fail 'Проверьте имена, формат и отсутствие дубликатов в deploy/.env.'

dotenv() { sed -n "s/^$1=//p" "$env_file"; }
previous_tag=$(dotenv APP_TAG)
domain=$(dotenv DOMAIN)
public_port=$(dotenv PUBLIC_PORT)
proxy_bind=$(dotenv PROXY_BIND)
db_password=$(dotenv POSTGRES_PASSWORD)

valid_tag "$previous_tag" || fail 'Укажите исходный APP_TAG в deploy/.env.'
[ "$(dotenv APP_ENV)" = prod ] || fail 'Для серверного стека задайте APP_ENV=prod.'
printf '%s\n' "$domain" | grep -Eq '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$' || fail 'DOMAIN должен содержать DNS-имя без схемы и порта.'
printf '%s\n' "$db_password" | grep -Eq '^[A-Za-z0-9]{24,}$' || fail 'Сгенерируйте отдельный пароль PostgreSQL из 24 и более латинских букв и цифр.'
unset db_password
valid_port() {
    printf '%s\n' "$1" | grep -Eq '^[1-9][0-9]{0,4}$' && [ "$1" -le 65535 ]
}
valid_port "$public_port" || fail 'PUBLIC_PORT должен содержать номер порта.'
case "$proxy_bind" in
    127.0.0.1:*) valid_port "${proxy_bind#*:}" || fail 'Укажите корректный порт loopback.' ;;
    0.0.0.0:8000) : ;;
    *) fail 'Разрешены привязка к loopback и согласованный порт ВМ 8000.' ;;
esac
case "$(dotenv LOG_LEVEL)" in
    DEBUG|INFO|WARNING|ERROR) : ;;
    *) fail 'Укажите допустимый LOG_LEVEL в deploy/.env.' ;;
esac

docker_local() {
    env -i PATH="$PATH" HOME="$HOME" docker -H unix:///var/run/docker.sock "$@"
}

dormito_compose() {
    env -i PATH="$PATH" HOME="$HOME" APP_TAG="$target_tag" \
        docker -H unix:///var/run/docker.sock compose -p dormitorepair \
        --project-directory "$deploy_dir" --env-file "$env_file" -f "$compose_file" "$@"
}

check_container() {
    container_labels=$(docker_local inspect --format '{{index .Config.Labels "com.docker.compose.project"}}|{{index .Config.Labels "com.docker.compose.project.config_files"}}|{{index .Config.Labels "com.docker.compose.service"}}' "$1")
    case "$container_labels" in
        "dormitorepair|$compose_file|app"|"dormitorepair|$compose_file|migrate"|"dormitorepair|$compose_file|db"|"dormitorepair|$compose_file|proxy") : ;;
        *) fail 'Обнаружен контейнер с неподтверждённой принадлежностью DormitoRepair.' ;;
    esac
}

# Прежде чем повторно использовать ресурсы, проверяем метки и все их подключения.
containers=$(docker_local ps -aq --no-trunc --filter label=com.docker.compose.project=dormitorepair)
for container_id in $containers; do check_container "$container_id"; done

for network_name in edge backend; do
    network="dormitorepair_$network_name"
    networks=$(docker_local network ls -q --filter "name=^${network}$")
    if [ -n "$networks" ]; then
        labels=$(docker_local network inspect --format '{{index .Labels "com.docker.compose.project"}}/{{index .Labels "com.docker.compose.network"}}' "$network")
        [ "$labels" = "dormitorepair/$network_name" ] || fail 'Сеть с этим именем принадлежит другому проекту.'
        members=$(docker_local network inspect --format '{{range $id, $member := .Containers}}{{println $id}}{{end}}' "$network")
        for container_id in $members; do check_container "$container_id"; done
    fi
done

for volume_name in pgdata app_logs; do
    volume="dormitorepair_$volume_name"
    volumes=$(docker_local volume ls -q --filter "name=^${volume}$")
    if [ -n "$volumes" ]; then
        labels=$(docker_local volume inspect --format '{{index .Labels "com.docker.compose.project"}}/{{index .Labels "com.docker.compose.volume"}}' "$volume")
        [ "$labels" = "dormitorepair/$volume_name" ] || fail 'Том с этим именем принадлежит другому проекту.'
        members=$(docker_local ps -aq --no-trunc --filter "volume=$volume")
        for container_id in $members; do check_container "$container_id"; done
    fi
done

dormito_compose config --quiet
image="$registry_repo:$target_tag"
printf 'Было: %s\n' "$previous_tag"
pull_output=$(docker_local pull "$image") || fail 'Образ приложения не загружен.'
digest=$(printf '%s\n' "$pull_output" | awk '$1 == "Digest:" { print $2 }')
printf '%s\n' "$digest" | grep -Eq '^sha256:[0-9a-f]{64}$' || fail 'Реестр не вернул digest образа.'
docker_local image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" |
    grep -Fxq "$registry_repo@$digest" || fail 'Digest локального образа не совпал с ответом реестра.'
printf 'Загружен %s@%s\n' "$image" "$digest"
dormito_compose pull --policy missing db proxy

dormito_compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 db
dormito_compose up -d --no-deps --no-build --pull never --force-recreate migrate
migration_id=$(dormito_compose ps -a -q migrate)
[ -n "$migration_id" ] || fail 'Мигратор не найден.'
check_container "$migration_id"
migration_code=$(timeout 120 env -i PATH="$PATH" HOME="$HOME" docker -H unix:///var/run/docker.sock wait "$migration_id") ||
    fail 'Истекло время ожидания мигратора.'
[ "$migration_code" = 0 ] || fail 'Не применены миграции. Проверьте журнал migrate. Предыдущее приложение сохранено.'

dormito_compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 app
app_id=$(dormito_compose ps -q app)
check_container "$app_id"
[ "$(docker_local inspect --format '{{.Image}}' "$app_id")" = "$(docker_local image inspect --format '{{.Id}}' "$image")" ] || fail 'Запущенный контейнер app не соответствует загруженному образу.'
dormito_compose up -d --no-deps --no-build --pull never proxy
dormito_compose exec -T proxy nginx -t

# Сохраняем публичные имя и порт для проверки SNI и сертификата на loopback.
address="$domain:$public_port:127.0.0.1:${proxy_bind#*:}"
attempt=0
until health=$(curl -q --noproxy '*' -fsS --max-time 4 --connect-to "$address" "https://$domain:$public_port/health" 2>/dev/null) &&
    [ "$(printf '%s' "$health" | tr -d '[:space:]')" = '{"status":"healthy","database":"ok"}' ]; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 10 ] || fail 'Прокси не подтвердил TLS и готовность приложения. APP_TAG хранит последний подтверждённый тег.'
    sleep 2
done

if [ "$previous_tag" != "$target_tag" ]; then
    temporary_env=$(mktemp "$env_file.deploy.XXXXXX")
    trap 'rm -f -- "$temporary_env"' EXIT
    awk '!/^APP_(TAG|PREVIOUS_TAG)=/' "$env_file" >"$temporary_env"
    printf 'APP_TAG=%s\nAPP_PREVIOUS_TAG=%s\n' "$target_tag" "$previous_tag" >>"$temporary_env"
    mv -f -- "$temporary_env" "$env_file"
    trap - EXIT
fi
printf 'Стало: %s, /health через прокси: 200\n' "$target_tag"
