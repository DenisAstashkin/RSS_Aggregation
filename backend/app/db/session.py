"""Подключение к PostgreSQL: engine, фабрика сессий и зависимость get_db."""
import logging
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger: logging.Logger = logging.getLogger(__name__)

# pool_pre_ping проверяет соединение перед выдачей из пула (защита от "мёртвых" соединений),
# pool_recycle пересоздаёт соединения старше 30 минут, чтобы их не закрыл сервер БД.
engine: Engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    pool_recycle=1800,
)

# expire_on_commit=False: объекты остаются доступными после commit (удобно для ответов API).
SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Зависимость FastAPI: выдаёт изолированную сессию БД на время запроса.

    Сессия гарантированно закрывается после запроса, соединение возвращается в пул.
    При ошибке БД выполняется откат транзакции, исключение пробрасывается дальше.

    Yields:
        Session: сессия SQLAlchemy для текущего запроса.
    """
    db: Session = SessionLocal()
    try:
        yield db
    except SQLAlchemyError:
        # Код 2002: не удалось выполнить транзакцию
        logger.error("[ERROR] [2002] Не удалось выполнить транзакцию, выполняется откат", exc_info=True)
        db.rollback()
        raise
    finally:
        db.close()
        logger.info("[INFO] Сессия БД закрыта, соединение возвращено в пул")
