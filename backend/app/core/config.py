"""Настройки приложения, читаются из переменных окружения и файла .env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Все параметры конфигурации приложения."""

    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    RSS_POLL_INTERVAL_SECONDS: int = 300
    API_PREFIX: str = "/api"
    PROJECT_NAME: str = "RSS Aggregator API"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings: Settings = Settings()
