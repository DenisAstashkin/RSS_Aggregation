# RSS Aggregator

Сервис агрегации и чтения RSS-лент на базе FastAPI, PostgreSQL, Redis и SPA-фронтенда за NGINX.

## Структура проекта

* **`.github/`** — конфигурации GitHub (CI/CD workflows, шаблоны PR/Issue).
* **`.venv/`** — локальное виртуальное окружение Python (не коммитится в Git).
* **`backend/`** — серверная часть приложения и фоновые воркеры:
  * **`app/api/v1/`** — эндпоинты REST API версии `v1`.
  * **`app/core/`** — конфигурация приложения (`config.py`), безопасность, логирование и общие утилиты.
  * **`app/db/`** — подключение к PostgreSQL, сессии и работа с движком БД.
  * **`app/models/`** — модели таблиц базы данных (`users`, `sources`, `posts`, `news_items`, `hidden_news` и др.).
  * **`app/schemas/`** — Pydantic-схемы валидации и сериализации.
  * **`app/services/`** — бизнес-логика, парсинг RSS-лент, работа с кэшем и очередями.
  * **`migrations/`** — SQL-миграции (`*.sql`), накатываемые автоматически при старте стека.
  * **`tests/`** — автотесты бекенда.
* **`frontend/`** — клиентское веб-приложение и конфигурация NGINX:
  * **`public/`** — статические ассеты, отдаваемые напрямую.
  * **`src/api/`** — клиентские запросы к backend API.
  * **`src/components/`** — переиспользуемые UI-компоненты.
  * **`src/pages/`** — страницы приложения.

---

## Быстрый старт

### 1. Настройка переменных окружения
Создайте файл `.env` в корне репозитория на основе `.env.example`:

```bash
cp .env.example .env
Основные параметры .env:

POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB — учётные данные и имя БД PostgreSQL.

DATABASE_URL — строка подключения к PostgreSQL для бекенда.

REDIS_URL — адрес подключения к Redis.

SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES — параметры генерации JWT-токенов.

RSS_POLL_INTERVAL_SECONDS — интервал опроса RSS-лент воркером в секундах.
```
### 2. Запуск стека в Docker Compose
Из корня проекта выполните:
```bash
docker compose up --build -d
```

### 3. Проверка работоспособности
Статус контейнеров:

```bash
docker compose ps -a
```

rss_db и rss_redis должны быть в статусе healthy, rss_migrate — Exited (0), а rss_backend, rss_worker и rss_frontend — Up.

Логи миграций и проверка таблиц:
```bash
docker compose logs migrate
docker compose exec db psql -U <пользователь> -d <название_БД> -c "\dt"
docker compose exec db psql -U <пользователь> -d <название_БД> -c "SELECT * FROM schema_migrations;"
```

Доступные адреса в браузере (используйте localhost, не 0.0.0.0):

- Веб-приложение (Frontend + NGINX): http://localhost

- Swagger UI (через прокси): http://localhost/api/docs

- Swagger UI (напрямую к бекенду): http://localhost:8000/api/docs

- Healthcheck API: http://localhost/api/health

### Разработка по направлениям
## Backend (*backend/app/*)

- При наличии docker-compose.override.yml с пробросом ./backend:/app и флагом --reload изменения в коде подхватываются автоматически.

- После изменения .env пересоздайте контейнеры для подхвата новых переменных:

```bash
docker compose up -d --force-recreate backend worker
```

- При изменении зависимостей (requirements.txt) или Dockerfile:
```bash
docker compose up --build -d backend
```

## Frontend (*frontend/*)
- Режим быстрой разработки (Hot-Reload): остановите контейнер frontend (если нужен свободный порт) и запустите dev-сервер локально:
```bash 
docker compose stop frontend
cd frontend
npm install
npm run dev
```

- Проверка сборки в Docker (NGINX на порту 80):
```bash
docker compose up --build -d frontend
```

## База данных и миграции (*backend/migrations/*)

- Новые миграции добавляются отдельным .sql файлом с возрастающим префиксом (например, 120220261200_add_index.sql). Уже применённые файлы не редактируются.

- Применить новые миграции без пересборки:
```bash
docker compose up -d
```

# Полная пересборка и сброс данных

- Пересборка образов с сохранением данных БД и Redis:
```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

- Полный сброс с очисткой томов (pgdata, redisdata) и накатом миграций с нуля:
```bash
docker compose down -v
docker compose up --build -d
```