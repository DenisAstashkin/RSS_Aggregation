# RSS Aggregator

Веб-сервис для сбора, чтения и управления RSS/Atom-лентами, а также создания и публикации университетских новостей. Проект объединяет публичную ленту университета и персональные подписки пользователей, поддерживает фильтрацию контента и его модерацию.

**Python 3.12 · FastAPI · PostgreSQL 16 · Redis 7 · JavaScript · Vite · NGINX · Docker Compose**

## Содержание

- [Возможности](#возможности)
- [Быстрый старт](#быстрый-старт)
- [Роли и тестовые учётные записи](#роли-и-тестовые-учётные-записи)
- [Технологический стек](#технологический-стек)
- [Архитектура](#архитектура)
- [База данных](#база-данных)
- [REST API](#rest-api)
- [Структура проекта](#структура-проекта)
- [Разработка и тестирование](#разработка-и-тестирование)
- [Эксплуатация](#эксплуатация)

## Возможности

- Регистрация, вход в систему и авторизация с помощью JWT-токенов.
- Добавление, редактирование, отключение и удаление собственных RSS/Atom-источников.
- Проверка RSS-ленты перед добавлением, ручное обновление и периодический фоновый парсинг.
- Единая лента с поиском, фильтрацией по источникам и категориям, сортировкой по дате публикации и пагинацией.
- Редактор собственных постов с базовым форматированием, обложкой, предпросмотром и сохранением черновиков.
- Публикация университетских новостей модератором.
- Глобальное скрытие, восстановление и необратимое удаление материалов с защитой от повторного импорта удалённых RSS-новостей.
- Разграничение прав доступа и изоляция персональных данных пользователей.

## Быстрый старт

### Требования

- Git.
- Docker Engine или Docker Desktop.
- Docker Compose v2.
- Доступ в интернет для первой сборки образов и загрузки внешних RSS-лент.

Локальная установка Python, Node.js, PostgreSQL и Redis для запуска через Docker не требуется.

### 1. Клонирование репозитория

```bash
git clone --branch dev https://github.com/DenisAstashkin/RSS_Aggregation.git
cd RSS_Aggregation
```

### 2. Первичная настройка

Создайте файл `.env` в корне проекта на основе шаблона:

```bash
cp .env.example .env
```

В Windows PowerShell используйте `Copy-Item .env.example .env`.

В шаблоне `SECRET_KEY` не задан. Сгенерируйте случайный ключ:

```bash
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_hex(32))"
```

Вставьте полученное значение в строку `SECRET_KEY=` файла `.env`. Ключ для JWT должен содержать не менее 32 байт. Не публикуйте `.env` и не сохраняйте секреты в Git.

Основные параметры конфигурации:

| Переменная | Значение из шаблона / назначение |
|---|---|
| `POSTGRES_USER` | `rss_user` — пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | `rss_password` — пароль для локальной разработки |
| `POSTGRES_DB` | `rss_db` — имя БД |
| `DATABASE_URL` | `postgresql+psycopg2://rss_user:rss_password@db:5432/rss_db` |
| `REDIS_URL` | `redis://redis:6379/0` |
| `SECRET_KEY` | Случайный секрет для подписи JWT; заполнить самостоятельно |
| `ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` — срок действия токена в минутах |
| `RSS_POLL_INTERVAL_SECONDS` | `300` — пауза между циклами опроса RSS в секундах |

Если изменены параметры PostgreSQL, соответствующим образом измените `DATABASE_URL`. Значения шаблона предназначены только для локального запуска.

### 3. Запуск приложения

После однократной подготовки `.env` весь стек запускается одной командой из корня репозитория:

```bash
docker compose up --build
```

Для запуска в фоновом режиме:

```bash
docker compose up --build -d
```

Docker Compose собирает образы, запускает PostgreSQL и Redis, выполняет SQL-миграции, затем запускает backend, worker и frontend.

### 4. Доступ к приложению

| Сервис | Адрес |
|---|---|
| Веб-приложение | [http://localhost](http://localhost) |
| Swagger UI | [http://localhost/api/docs](http://localhost/api/docs) |
| ReDoc | [http://localhost/api/redoc](http://localhost/api/redoc) |
| OpenAPI JSON | [http://localhost/api/openapi.json](http://localhost/api/openapi.json) |
| Проверка доступности backend | [http://localhost/api/health](http://localhost/api/health) |
| Backend напрямую | [http://localhost:8000/api/docs](http://localhost:8000/api/docs) |

Проверка состояния контейнеров:

```bash
docker compose ps -a
docker compose logs migrate
```

Ожидаемое состояние: `db` и `redis` — healthy, `migrate` — Exited (0), `backend`, `worker` и `frontend` — запущены. Завершение контейнера миграций с кодом 0 является штатным поведением.

## Роли и тестовые учётные записи

В приложении определены две роли зарегистрированных пользователей: `user` (читатель) и `admin` (модератор). Гость — неавторизованный посетитель, а не отдельная роль в БД.

| Возможность | Гость | Читатель | Модератор |
|---|:---:|:---:|:---:|
| Просмотр публичной университетской ленты | ✓ | ✓ | ✓ |
| Просмотр собственных RSS-подписок | — | ✓ | ✓ |
| Управление собственными RSS-источниками | — | ✓ | ✓ |
| Просмотр агрегированных RSS-материалов всех подписчиков | — | — | ✓ |
| Создание и редактирование собственных черновиков | — | ✓ | ✓ |
| Публикация университетских новостей | — | — | ✓ |
| Глобальное скрытие, восстановление и удаление новостей | — | — | ✓ |

Модератор может модерировать материалы других пользователей, но не может редактировать или вручную обновлять чужие подписки. Доступ к черновикам ограничен их владельцами. Право публикации проверяется сервером.

### Создание тестовых пользователей

В новой базе готовые учётные записи отсутствуют. Для локальной демонстрации зарегистрируйте через [страницу регистрации](http://localhost/register.html) две учётные записи:

| Роль | Email | Пароль для локального теста |
|---|---|---|
| Читатель | `reader@example.org` | `ReaderDemo-2026` |
| Модератор | `moderator@example.org` | `ModeratorDemo-2026` |

При регистрации автоматически назначается роль `user`. Для назначения роли модератора выполните **только в локальной тестовой базе**:

```bash
docker compose exec db psql -U rss_user -d rss_db -c "UPDATE users SET role = 'admin' WHERE email = 'moderator@example.org';"
```

Если параметры БД были изменены, укажите свои имя пользователя и имя базы. После изменения роли повторно войдите в приложение.

Приведённые выше пароли — демонстрационные значения, которые необходимо задать при регистрации. Не используйте их в реальном развёртывании.


## Технологический стек

| Уровень | Технологии |
|---|---|
| Frontend | HTML5, CSS3, JavaScript |
| Сборка | Vite 5, Node.js 20 |
| Веб-сервер | NGINX 1.27 |
| Backend | Python 3.12, FastAPI 0.115, Uvicorn |
| Валидация | Pydantic |
| База данных | PostgreSQL 16 |
| Доступ к данным | SQLAlchemy 2, psycopg2 |
| Авторизация | JWT, python-jose, Passlib / bcrypt |
| RSS/Atom | feedparser, HTTP(S) |
| Фоновая обработка | Python Worker |
| Координация опроса | Redis 7 |
| Документация API | OpenAPI, Swagger UI, ReDoc |
| Инфраструктура | Docker, Docker Compose |
| Тестирование | pytest; Node.js test runner и Playwright Core |

## Архитектура

Проект построен по принципу API-first: клиентская и серверная части разделены, обмен данными осуществляется через версионированный REST API (`/api/v1`) в формате JSON.

Frontend представляет собой **MPA (Multi-Page Application)**: страницы `.html` собираются Vite, используют общий JavaScript и CSS и обслуживаются NGINX. Запросы к `/api/` проксируются на FastAPI. Это не React SPA.

```mermaid
flowchart LR
    Client["Браузер / MPA"] <-->|HTTP| Frontend["frontend / NGINX"]
    Frontend <-->|REST / JSON| Backend["backend / FastAPI"]
    Backend <-->|SQLAlchemy| DB[("db / PostgreSQL")]
    Worker["worker / Python"] <-->|SQLAlchemy| DB
    Backend -->|"Ручное обновление"| Import["Общий код импорта RSS"]
    Worker -->|"Периодический опрос"| Import
    Import <-->|SQLAlchemy| DB
    Import <-->|Блокировки и состояние| Redis[("redis / Redis")]
    Import <-->|RSS / Atom| RSS["Внешние RSS-источники"]
    Migrate["migrate / SQL"] -->|Миграции| DB
```

Блок «Общий код импорта RSS» обозначает функции Python, выполняемые в процессе backend при ручном обновлении и в процессе worker при периодическом опросе. Это не отдельный контейнер. Redis используется для координации и хранения состояния опроса, а не как очередь задач.

### Сервисы Docker Compose

| Сервис | Назначение | Порт на хосте |
|---|---|---:|
| `frontend` | Отдача HTML/CSS/JS и проксирование API | 80 |
| `backend` | REST API, авторизация, бизнес-логика и ручной импорт | 8000 |
| `worker` | Периодическое обновление активных RSS-источников | — |
| `db` | Хранение данных приложения | 5432 |
| `redis` | Блокировки и состояние обновления RSS | 6379 |
| `migrate` | Однократное применение SQL-миграций | — |

### Импорт и модерация RSS

1. Worker выбирает активные источники из PostgreSQL. Ручное обновление запускается через REST API владельцем источника.
2. Общая функция `process_source` координирует опрос с помощью Redis.
3. Парсер получает RSS/Atom по HTTP(S), разбирает записи и сохраняет новые материалы в PostgreSQL, проверяя дубликаты и ранее удалённые идентичности.
4. Обновляются состояние источника, время успешного парсинга и признак ошибки опроса.
5. Backend объединяет доступные RSS-новости и опубликованные модераторами посты в единую ленту.

Глобальное скрытие сохраняет правило для связанных GUID и ссылок в пределах одного URL ленты. При необратимом удалении скрытой RSS-новости удаляются её сохранённые копии, а идентификационные хеши остаются в БД и исключают повторный импорт известных идентичностей.

Сервер проверяет принадлежность источников и постов пользователю, роль модератора, корректность JWT и доступность новостей при открытии прямых ссылок. Проверка URL RSS ограничивает обращения к публичным HTTP(S)-ресурсам, в том числе при перенаправлениях.

## База данных

Реляционная схема PostgreSQL формируется последовательными SQL-миграциями из [backend/migrations/](backend/migrations/). В ней используются первичные и внешние ключи, ограничения уникальности и индексы.

| Таблица | Назначение |
|---|---|
| `users` | Пользователи, хеши паролей и роли |
| `sources` | Персональные RSS-источники |
| `news_items` | Агрегированные новости |
| `posts` | Собственные посты, публикации и черновики |
| `hidden_news` | Сохранённые прежние персональные скрытия |
| `global_hidden_rss` | Правила глобального скрытия RSS-записей |
| `deleted_rss` | Хеши идентичностей необратимо удалённых RSS-записей |
| `schema_migrations` | Служебный журнал применённых миграций |

```mermaid
erDiagram
    users ||--o{ sources : owns
    users ||--o{ posts : creates
    users ||--o{ hidden_news : owns
    sources ||--o{ news_items : contains
    sources ||--o{ hidden_news : identifies
```

Все пять внешних ключей обязательны у дочерних записей и используют `ON DELETE CASCADE`. Таблицы `global_hidden_rss`, `deleted_rss` и `schema_migrations` не имеют внешних ключей. Для правил модерации сопоставление выполняется на уровне приложения.

Основные ограничения уникальности: email пользователя, пара `(user_id, url)` для источников, пара `(source_id, external_id)` для новостей и тройка `(user_id, source_id, external_id)` для личных скрытий. Индексы предусмотрены для email, внешних ключей, названий и дат публикации новостей.

## REST API

Актуальная интерактивная документация доступна в [Swagger UI](http://localhost/api/docs). Базовый URL API при локальном запуске — `http://localhost/api/v1`.

Для защищённых операций передавайте заголовок `Authorization: Bearer <access_token>`. В Swagger UI токен можно ввести через кнопку **Authorize**.

### Основные эндпоинты

| Метод | Путь относительно `/api/v1` | Назначение / доступ |
|---|---|---|
| POST | `/auth/register` | Регистрация |
| POST | `/auth/login` | Вход и получение JWT |
| GET | `/users/me` | Профиль авторизованного пользователя |
| GET | `/sources` | Собственные RSS-источники |
| POST | `/sources` | Добавление источника |
| POST | `/sources/preview` | Проверка RSS и предпросмотр заголовков |
| PATCH | `/sources/{source_id}` | Изменение собственного источника |
| DELETE | `/sources/{source_id}` | Удаление собственного источника |
| POST | `/sources/{source_id}/refresh` | Ручное обновление одного источника |
| POST | `/sources/refresh` | Пакетное обновление (от 1 до 5 ID) |
| GET | `/news` | Доступная лента, в том числе для гостя |
| GET | `/news/sources` | Источники для фильтрации доступной ленты |
| GET | `/news/{news_id}` | Просмотр доступной RSS-новости |
| GET | `/news/posts/{post_id}` | Просмотр доступной публикации |
| GET | `/news/hidden` | Скрытые материалы, только модератор |
| POST / DELETE | `/news/{item_id}/hide` | Скрытие / восстановление RSS-новости, модератор |
| POST / DELETE | `/news/posts/{item_id}/hide` | Скрытие / восстановление публикации, модератор |
| DELETE | `/news/{item_id}/permanent` | Необратимое удаление скрытой RSS-новости |
| DELETE | `/news/posts/{item_id}/permanent` | Необратимое удаление скрытой публикации |
| GET / POST | `/posts` | Список собственных постов / создание |
| GET / PATCH / DELETE | `/posts/{post_id}` | Просмотр / изменение / удаление собственного поста |

Для `GET /news` доступны параметры `source_id`, `search`, `category` (`university` или `external`), `limit` и `offset`.

### Примеры запросов

Примеры рассчитаны на Bash. В Windows можно выполнить аналогичные запросы через Swagger UI.

**Регистрация читателя:**

```bash
curl -X POST http://localhost/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"reader@example.org","password":"ReaderDemo-2026"}'
```

Если этот пользователь уже создан через интерфейс, повторно регистрировать его не нужно.

**Получение JWT:**

```bash
curl -X POST http://localhost/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"login":"reader@example.org","password":"ReaderDemo-2026"}'
```

Скопируйте значение `access_token` из ответа:

```bash
TOKEN='ВСТАВЬТЕ_ПОЛУЧЕННЫЙ_ACCESS_TOKEN'
```

**Получение собственного профиля:**

```bash
curl http://localhost/api/v1/users/me \
  -H "Authorization: Bearer $TOKEN"
```

**Добавление RSS-источника:**

Замените URL в примере на действительный публичный адрес RSS/Atom-ленты.

```bash
curl -X POST http://localhost/api/v1/sources \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.org/feed.xml","title":"Мой RSS-источник"}'
```

**Ручное обновление источника:**

```bash
SOURCE_ID=1  # замените на id созданного источника
curl -X POST "http://localhost/api/v1/sources/$SOURCE_ID/refresh" \
  -H "Authorization: Bearer $TOKEN"
```

**Просмотр и фильтрация ленты:**

```bash
curl 'http://localhost/api/v1/news?category=university&limit=20&offset=0'
curl 'http://localhost/api/v1/news?category=external&limit=20&offset=0' \
  -H "Authorization: Bearer $TOKEN"
```

**Создание черновика поста:**

```bash
curl -X POST http://localhost/api/v1/posts \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Тестовый пост","content_html":"<p>Текст публикации</p>","publish":false}'
```

**Публикация собственного поста модератором:**

Получите токен модератора через `POST /auth/login` с его учётными данными, создайте черновик от его имени и используйте ID этого черновика.

```bash
MODERATOR_TOKEN='ВСТАВЬТЕ_ACCESS_TOKEN_МОДЕРАТОРА'
POST_ID=1  # замените на id черновика модератора
curl -X PATCH "http://localhost/api/v1/posts/$POST_ID" \
  -H "Authorization: Bearer $MODERATOR_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"publish":true}'
```

**Скрытие и восстановление RSS-новости модератором:**

```bash
NEWS_ID=1  # замените на id RSS-новости из ленты
curl -X POST "http://localhost/api/v1/news/$NEWS_ID/hide" \
  -H "Authorization: Bearer $MODERATOR_TOKEN"

curl -X DELETE "http://localhost/api/v1/news/$NEWS_ID/hide" \
  -H "Authorization: Bearer $MODERATOR_TOKEN"
```

Успешные операции скрытия и восстановления возвращают `204 No Content`.

## Структура проекта

```text
RSS_Aggregation/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # HTTP-маршруты REST API
│   │   ├── core/            # конфигурация и безопасность
│   │   ├── db/              # подключение к БД и сессии SQLAlchemy
│   │   ├── models/          # ORM-модели
│   │   ├── schemas/         # Pydantic-схемы
│   │   ├── services/        # бизнес-логика, RSS, Redis
│   │   ├── main.py          # точка входа FastAPI
│   │   └── worker.py        # периодический опрос RSS
│   ├── migrations/          # версионные SQL-миграции
│   ├── tests/               # тесты backend
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── assets/              # изображения и другие ресурсы
│   ├── css/                 # стили страниц
│   ├── js/                  # JavaScript, API-клиент, логика интерфейса
│   ├── tests/               # тесты интерфейса
│   ├── *.html               # страницы MPA
│   ├── vite.config.js
│   ├── package.json
│   ├── nginx.conf
│   └── Dockerfile
├── .github/
├── .env.example
├── docker-compose.yml
├── docker-compose.override.yml
└── README.md
```

## Разработка и тестирование

### Frontend

Для локальной разработки интерфейса при работающем backend:

```bash
cd frontend
npm install
npm run dev
```

Vite проксирует запросы `/api` на `http://127.0.0.1:8000`. Обычно dev-сервер доступен на `http://localhost:5173`. Для изменения собранного frontend в Docker:

```bash
docker compose up --build -d frontend
```

### Backend

Файл `docker-compose.override.yml` автоматически подключается при обычном запуске Compose: каталог `backend/` монтируется в контейнеры, backend запускается с `--reload`. Для подхвата изменений worker следует перезапустить:

```bash
docker compose restart worker
```

### Тесты

В [backend/tests/](backend/tests/) находятся тесты API, парсинга, фонового опроса, модерации, Redis и безопасности запросов RSS.

Запуск основных тестов в работающем контейнере:

```bash
docker compose exec backend python -m pytest -q -k "not test_docker_compose_runs_real_worker_module"
```

Тест конфигурации Compose исключён из этой команды, поскольку корневые Compose-файлы не входят в каталог `/app` контейнера. Для запуска всего набора с доступом к корню репозитория (Bash):

```bash
docker compose run --rm -v "$PWD:/repo" -w /repo/backend -e PYTHONPATH=/repo/backend backend python -m pytest -q
```

Часть интеграционных тестов RSS дополнительно требует переменную `RSS_TEST_DATABASE_URL` со строкой подключения к отдельной тестовой PostgreSQL; без неё такие тесты пропускаются.

Тесты frontend находятся в `frontend/tests/` и используют Node.js test runner и Playwright Core. При установленном Microsoft Edge:

```bash
cd frontend
npm install
npm install --no-save playwright-core
node --test
```

Браузер по умолчанию — Edge (`msedge`), его можно изменить переменной `BROWSER_CHANNEL`. Тесты подменяют ответы API для проверки поведения интерфейса.

## Эксплуатация

**Просмотр логов:**

```bash
docker compose logs -f backend worker
```

**Остановка без удаления данных:**

```bash
docker compose down
```

Данные PostgreSQL и Redis сохраняются в именованных томах `pgdata` и `redisdata`. В отличие от обычного `down`, команда `docker compose down -v` удаляет эти тома и все хранящиеся в них данные; не используйте её при штатном обновлении.

**Применение новых SQL-миграций и обновление приложения:**

Перед обновлением сделайте резервную копию БД. Добавляйте миграции новыми `.sql`-файлами с возрастающими префиксами, не изменяя уже применённые файлы. Сервис `migrate` ведёт историю применённых миграций в `schema_migrations`. Например, для остановки и повторного запуска стека с сохранением томов:

```bash
docker compose down
docker compose up --build -d
```

**Запуск без development-override:**

```bash
docker compose -f docker-compose.yml up --build -d
```

Текущая конфигурация предназначена прежде всего для локального запуска и демонстрации. Для размещения на публичном сервере необходимо отдельно настроить HTTPS, надёжные секреты, резервное копирование и ограничение доступа к портам PostgreSQL, Redis и backend. Тестовые учётные данные не предназначены для публичного развёртывания.
