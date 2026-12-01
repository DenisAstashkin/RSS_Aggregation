from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Класс с параметрами сервиса
    """   

    PROJECT_NAME: str = "RSS Aggregator API"    # Название проекта
    API_PREFIX: str = "/api"                    # Префекс API

    DATABASE_URL: str = "unknown"               # URL для подключения к БД
    REDIS_URL: str = "unknown"                  # URL для подключения к Redis

    SECRET_KEY: str = "unknown"                 # Секретный ключ для подписания JWT-токенов
    ALGORITHM: str = "HS256"                    # Алгоритм шифрования
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # Время жизни JWT-токенов

    RSS_POLL_INTERVAL_SECONDS: int = 300        # Интервал опроса RSS источников
    CORS_ORIGINS: list[str] = ["http://localhost", "http://localhost:5173", "http://127.0.0.1"]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()