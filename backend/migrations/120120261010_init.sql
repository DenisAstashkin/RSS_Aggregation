-- 1. Пользователи (RBAC / изоляция данных)
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'user', -- 'user' | 'admin'
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);

-- 2. Источники RSS-лент пользователя
CREATE TABLE IF NOT EXISTS sources (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    title VARCHAR(255) NOT NULL DEFAULT '',
    status VARCHAR(32) NOT NULL DEFAULT 'active', -- 'active' | 'error'
    last_parsed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_sources_user_url UNIQUE (user_id, url)
);

CREATE INDEX IF NOT EXISTS ix_sources_user_id ON sources (user_id);

-- 3. Агрегированные новости из RSS
CREATE TABLE IF NOT EXISTS news_items (
    id SERIAL PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    external_id VARCHAR(512) NOT NULL,
    title VARCHAR(512) NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL,
    published_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_news_source_external UNIQUE (source_id, external_id)
);

CREATE INDEX IF NOT EXISTS ix_news_items_source_id ON news_items (source_id);
CREATE INDEX IF NOT EXISTS ix_news_items_published_at ON news_items (published_at DESC);
CREATE INDEX IF NOT EXISTS ix_news_items_title ON news_items (title);

-- 4. Скрытые/удалённые новости (чтобы не возвращались при повторном парсинге)
CREATE TABLE IF NOT EXISTS hidden_news (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    external_id VARCHAR(512) NOT NULL,
    hidden_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_hidden_user_source_ext UNIQUE (user_id, source_id, external_id)
);

CREATE INDEX IF NOT EXISTS ix_hidden_news_user_source ON hidden_news (user_id, source_id);

-- 5. Собственные посты пользователя
CREATE TABLE IF NOT EXISTS posts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    content_html TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_posts_user_id ON posts (user_id);
CREATE INDEX IF NOT EXISTS ix_posts_created_at ON posts (created_at DESC);