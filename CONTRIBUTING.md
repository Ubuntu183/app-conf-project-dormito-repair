# Правила работы в команде

## Git-стратегия

Используем Trunk-Based Development с короткими ветками и обязательным Pull Request. `main` — единственная постоянная ветка разработки. Обычную рабочую ветку создаём от актуального `origin/main` и вливаем в `main` в течение двух рабочих дней. Крупные задачи делим на части, которые можно проверить отдельно.

```text
main                   A-------------------------B
                        \                       /
feature/ticket-schema    C---D---[PR + approval]
```

Ветка начинается от `A`. После ревью `Squash and merge` объединяет изменения PR в коммит `B`.

### Ветвление

- `main` — стабильная версия.
- `feature/<задача>` — новая функция, например `feature/version-endpoint`.
- `bugfix/<ошибка>` — исправление, например `bugfix/ticket-status`.
- `docs/<тема>` — документация, например `docs/api-usage` или `docs/pr-template`.

### Коммиты

Используем [Conventional Commits](https://www.conventionalcommits.org/).

- `feat:` — новая функция
- `fix:` — исправление ошибки
- `docs:` — изменения в документации
- `style:` — форматирование кода
- `refactor:` — рефакторинг
- `test:` — добавление тестов
- `chore:` — рутинные задачи

Примеры из истории репозитория

- `feat: add initial FastAPI application with health check`
- `docs: describe project domain in README`

## Code Review

### Регламент code review

- При открытии PR автор запрашивает ревью у сокомандника. Для слияния нужно минимум одно одобрение от другого участника команды.
- Первый ответ ревьюера ожидается в течение 24 часов после запроса. Если ответа нет, автор обращается ко второму сокоманднику.
- Автор отвечает на каждое замечание правкой или обоснованием. Обсуждение с сокомандником закрывает тот, кто его начал. Обсуждение с внешним ревьюером закрывает автор PR после подтверждения ревьюера в этой ветке обсуждения или после его Approve.
- Если после двух кругов ревью разногласие осталось, команда обсуждает его на встрече. Нерешённое замечание к ADR фиксируют в разделе «Риски и митигация».

### Критерии approval

Ревьюер ставит Approve после выполнения всех пунктов.

1. Описание PR и чек-лист автора заполнены.
2. Имя ветки соответствует разделу «Ветвление», сообщения коммитов — Conventional Commits.
3. В diff отсутствуют `.env`, ключи, пароли и токены.
4. Шаги из раздела «Как проверить» дают заявленный результат. В PR с кодом ревьюер запускает приложение, проверяет `GET /health` и затронутый сценарий.
5. Автор ответил на прежние замечания, обсуждения закрыты.

Если пункт не выполнен, ревьюер выбирает Request changes и указывает номер пункта.

### Разрешение конфликтов в коде

Если GitHub показывает `This branch has conflicts that must be resolved`, перейдите в ветку PR, обновите ссылки на GitHub и влейте актуальную `main`.

```bash
git switch <ветка-PR>
git fetch origin
git merge origin/main
```

Разрешите конфликты в указанных файлах и удалите маркеры `<<<<<<<`, `=======`, `>>>>>>>`. Повторите проверку из описания PR и опубликуйте правку.

```bash
git add <исправленные-файлы>
git commit -m "chore: resolve merge conflict with main"
git push
```

После изменения PR GitHub сбрасывает прежнее одобрение. Запросите ревью повторно.

## Защита ветки

Для `main` действует ruleset `protect-main` в статусе Active. Список исключений пуст. Изменения принимаются через PR с одним одобрением, закрытыми обсуждениями и новым ревью после изменений. Правило требует линейную историю, блокирует force-push и разрешает только Squash. GitHub удаляет рабочую ветку после слияния.

`Restrict deletions` включено. На ветке по умолчанию удаление экспериментом не проверялось.

GitHub отклонил две проверки на `main` с кодом `GH013`. При прямом push сервер вернул `Changes must be made through a pull request.`, при force-push — `Cannot force-push to this branch`. После проверок `main` осталась на `11a1230`.

- Require status checks to pass — обязательны `lint`, `secrets`, `test` и `build` из GitHub Actions, workflow `.github/workflows/ci.yml`. Require branches to be up to date выключено.

## Как запустить линтеры локально

Перед push из корня проекта запустите те же проверки, что джоб `lint`.

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy .
```

Замечания формата исправляет `uv run ruff format .`. Фиксируйте форматирование отдельным коммитом `style:`.

Если в корне клона осталось виртуальное окружение `venv/`, запустите `uv run mypy . --exclude "^venv/"`.

## Как запустить тесты локально

Полный набор тестов использует отдельную PostgreSQL 16. На ноутбуке запустите одноразовый контейнер `dormito-p6-test-db` на порту `55432`, доступном только с локальной машины. Команды выполняются из корня репозитория.

```bash
(
  set -e
  uv sync --locked
  docker run -d --name dormito-p6-test-db -e POSTGRES_PASSWORD=postgres -p 127.0.0.1:55432:5432 postgres:16
  trap 'docker rm -fv dormito-p6-test-db' EXIT
  for attempt in {1..30}; do
    if docker exec dormito-p6-test-db pg_isready -h 127.0.0.1 -U postgres; then break; fi
    sleep 1
  done
  docker exec dormito-p6-test-db pg_isready -h 127.0.0.1 -U postgres
  export APP_ENV=dev
  test_password=postgres
  export DATABASE_URL="postgresql://postgres:${test_password}@127.0.0.1:55432/postgres"
  uv run alembic upgrade head
  uv run pytest --cov --cov-report=term-missing
)
```

```powershell
& {
    uv sync --locked
    if ($LASTEXITCODE -ne 0) { throw 'uv sync завершился ошибкой' }
    docker run -d --name dormito-p6-test-db -e POSTGRES_PASSWORD=postgres -p 127.0.0.1:55432:5432 postgres:16
    if ($LASTEXITCODE -ne 0) { throw 'Тестовый контейнер не запущен' }
    $previousUrl = $env:DATABASE_URL
    $previousMode = $env:APP_ENV
    try {
        for ($attempt = 1; $attempt -le 30; $attempt++) {
            docker exec dormito-p6-test-db pg_isready -h 127.0.0.1 -U postgres
            if ($LASTEXITCODE -eq 0) { break }
            Start-Sleep -Seconds 1
        }
        if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL не готова' }
        $testPassword = 'postgres'
        $env:APP_ENV = 'dev'
        $env:DATABASE_URL = "postgresql://postgres:${testPassword}@127.0.0.1:55432/postgres"
        uv run alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'Миграции завершились ошибкой' }
        uv run pytest --cov --cov-report=term-missing
        if ($LASTEXITCODE -ne 0) { throw 'Тесты завершились ошибкой' }
    } finally {
        $env:DATABASE_URL = $previousUrl
        $env:APP_ENV = $previousMode
        docker rm -fv dormito-p6-test-db
    }
}
```

Без Docker можно задать `DATABASE_URL` для выделенной тестовой PostgreSQL 16, выставить `APP_ENV=dev` и выполнить те же команды `uv`. Без доступной PostgreSQL можно проверить SQL миграций командой `uv run alembic upgrade head --sql` с `DATABASE_URL=postgresql://127.0.0.1/offline`; полный прогон выполняется в CI.

## Встречи команды

- Встречаемся два раза в неделю. Дополнительные встречи при необходимости согласуем в общем чате.
- Рабочие вопросы обсуждаем в [командном чате Telegram](https://web.telegram.org/k/#-5547504112).
- Время ответа на сообщения: в течение 24 часов

## Разрешение конфликтов

1. Обсуждаем вопрос в команде.
2. Принимаем решение большинством голосов.
3. Если решение найти не удаётся, обращаемся к преподавателю.

## Контакты

- Тимлид — Влад Грязных, Telegram [@vlad_non_vampire](https://t.me/vlad_non_vampire).
- Техлид — Артём Сароян, Telegram [@ubuntu132](https://t.me/ubuntu132).
- Разработчик, мастер линий — Игорь Дерюгин, Telegram [@Igrick_I](https://t.me/Igrick_I).
