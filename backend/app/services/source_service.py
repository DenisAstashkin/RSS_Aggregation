"""Бизнес-логика RSS-источников: CRUD, валидация ленты, проверка владельца."""
import logging
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Source
from app.schemas.source import SourceCreate, SourceUpdate
from app.services.rss_parser import FeedError, fetch_and_parse, validate_feed

logger: logging.Logger = logging.getLogger(__name__)

# Коды ошибок из протокола разработки
ERR_REMOTE_UNAVAILABLE: int = 1001
ERR_INVALID_DATA: int = 1002
ERR_DB_TRANSACTION: int = 2002
ERR_DB_FETCH: int = 2003


def _error(status_code: int, code: int, message: str) -> HTTPException:
    """Собирает HTTPException с внутренним кодом ошибки в detail."""
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _save(db: Session, action: str, obj: Optional[Any] = None) -> None:
    """Коммитит транзакцию, при ошибке откатывает и бросает HTTPException.

    Args:
        db: сессия БД.
        action: описание операции для логов.
        obj: объект, который нужно обновить после коммита (refresh).
    """
    try:
        db.commit()
        if obj is not None:
            db.refresh(obj)
    # IntegrityError — подкласс SQLAlchemyError, поэтому ловим его первым
    except IntegrityError as exc:
        db.rollback()
        logger.error("[ERROR] Конфликт данных при операции '%s': %s", action, exc)
        raise _error(status.HTTP_409_CONFLICT, ERR_DB_TRANSACTION, "Конфликт данных") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("[ERROR] Не удалось выполнить транзакцию '%s': %s", action, exc)
        raise _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            ERR_DB_TRANSACTION,
            "Не удалось выполнить транзакцию",
        ) from exc
    finally:
        logger.debug("Транзакция '%s' завершена", action)


def _get_owned_source(db: Session, user_id: int, source_id: int) -> Source:
    """Возвращает источник, принадлежащий пользователю, иначе 404.

    Чужой источник тоже даёт 404, чтобы не раскрывать его существование.
    """
    try:
        source: Optional[Source] = (
            db.query(Source)
            .filter(Source.id == source_id, Source.user_id == user_id)
            .first()
        )
    except SQLAlchemyError as exc:
        logger.error("[ERROR] Не удалось получить источник id=%s: %s", source_id, exc)
        raise _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR, ERR_DB_FETCH, "Не удалось получить данные"
        ) from exc

    if source is None:
        logger.info("[INFO] Источник id=%s не найден для user_id=%s", source_id, user_id)
        raise _error(status.HTTP_404_NOT_FOUND, ERR_INVALID_DATA, "Источник не найден")
    return source


def create_source(db: Session, user_id: int, data: SourceCreate) -> Source:
    """Добавляет RSS/Atom-источник пользователю после проверки ленты."""
    url: str = str(data.url)

    # Дубликат проверяем до обращения к сети, чтобы не тратить запрос впустую
    try:
        duplicate: Optional[Source] = (
            db.query(Source).filter(Source.user_id == user_id, Source.url == url).first()
        )
    except SQLAlchemyError as exc:
        logger.error("[ERROR] Не удалось проверить дубликат источника: %s", exc)
        raise _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR, ERR_DB_FETCH, "Не удалось получить данные"
        ) from exc
    if duplicate is not None:
        logger.info("[INFO] Дублирующий источник пользователя id=%s", user_id)
        raise _error(status.HTTP_409_CONFLICT, ERR_INVALID_DATA, "Источник уже добавлен")

    try:
        validate_feed(url)
    except FeedError as exc:
        logger.info("[INFO] Лента пользователя id=%s отклонена: %s", user_id, type(exc).__name__)
        raise _error(
            422,
            ERR_INVALID_DATA,
            f"Ссылка не является доступной RSS/Atom-лентой: {exc}",
        ) from exc
    except Exception as exc:  # непредвиденная ошибка сети/парсера
        logger.error("[ERROR] Непредвиденная ошибка при проверке ленты user=%s: %s", user_id, type(exc).__name__)
        raise _error(
            status.HTTP_502_BAD_GATEWAY, ERR_REMOTE_UNAVAILABLE, "Удалённый сервис недоступен"
        ) from exc

    source: Source = Source(user_id=user_id, url=url, title=data.title or url, description=data.description or "", status="active")
    db.add(source)
    _save(db, "создание источника", source)
    logger.info("[INFO] Добавлен источник id=%s для user_id=%s", source.id, user_id)
    return source


def list_sources(db: Session, user_id: int, skip: int = 0, limit: int = 50) -> list[Source]:
    """Возвращает источники пользователя (новые первыми)."""
    try:
        sources: list[Source] = (
            db.query(Source)
            .filter(Source.user_id == user_id)
            .order_by(Source.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error("[ERROR] Не удалось получить список источников: %s", exc)
        raise _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR, ERR_DB_FETCH, "Не удалось получить данные"
        ) from exc
    logger.info("[INFO] Получено источников: %s (user_id=%s)", len(sources), user_id)
    return sources


def update_source(db: Session, user_id: int, source_id: int, data: SourceUpdate) -> Source:
    """Обновляет title и/или status (active/disabled) своего источника."""
    source: Source = _get_owned_source(db, user_id, source_id)

    changes: dict[str, Any] = data.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(source, field, value)

    _save(db, "обновление источника", source)
    logger.info("[INFO] Обновлён источник id=%s: %s", source_id, list(changes))
    return source


def delete_source(db: Session, user_id: int, source_id: int) -> None:
    """Удаляет свой источник."""
    source: Source = _get_owned_source(db, user_id, source_id)
    db.delete(source)
    _save(db, "удаление источника")
    logger.info("[INFO] Удалён источник id=%s (user_id=%s)", source_id, user_id)


def preview_source(data: SourceCreate) -> dict:
    """Actual parser result, no rows created and no HTML from feed accepted as markup."""
    try:
        items = fetch_and_parse(str(data.url))
    except FeedError as exc:
        raise _error(422, ERR_INVALID_DATA, "Не удалось прочитать доступную RSS/Atom-ленту") from exc
    return {"total": len(items), "headlines": [item.title or "(Без заголовка)" for item in items[:5]]}


def refresh_source(db: Session, user_id: int, source_id: int) -> dict:
    from app.worker import PollBusy, process_source
    source = _get_owned_source(db, user_id, source_id)
    if source.status == "disabled":
        return {"id": source.id, "result":"disabled", "new_items":0}
    try:
        added, failed = process_source(db, source, manual=True)
    except PollBusy:
        return {"id": source.id, "result":"busy", "new_items":0}
    return {"id": source.id, "result":"error" if failed else "ok", "new_items": added}
