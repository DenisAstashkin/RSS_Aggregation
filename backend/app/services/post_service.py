"""Бизнес-логика пользовательских постов: CRUD с проверкой владельца."""
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Post
from app.schemas.post import PostCreate, PostUpdate

logger: logging.Logger = logging.getLogger(__name__)

# Коды ошибок из протокола разработки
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


def get_post(db: Session, user_id: int, post_id: int) -> Post:
    """Возвращает пост пользователя, иначе 404.

    Чужой пост тоже даёт 404, чтобы не раскрывать его существование.
    """
    try:
        post: Optional[Post] = (
            db.query(Post).filter(Post.id == post_id, Post.user_id == user_id).first()
        )
    except SQLAlchemyError as exc:
        logger.error("[ERROR] Не удалось получить пост id=%s: %s", post_id, exc)
        raise _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR, ERR_DB_FETCH, "Не удалось получить данные"
        ) from exc

    if post is None:
        logger.info("[INFO] Пост id=%s не найден для user_id=%s", post_id, user_id)
        raise _error(status.HTTP_404_NOT_FOUND, ERR_INVALID_DATA, "Пост не найден")
    logger.info("[INFO] Получен пост id=%s (user_id=%s)", post_id, user_id)
    return post


def create_post(db: Session, user_id: int, data: PostCreate) -> Post:
    """Создаёт пост от имени пользователя."""
    post: Post = Post(user_id=user_id, title=data.title, content_html=data.content_html, cover_data_url=data.cover_data_url)
    if data.publish:
        post.published_at = datetime.now(timezone.utc)
    db.add(post)
    _save(db, "создание поста", post)
    logger.info("[INFO] Создан пост id=%s (user_id=%s)", post.id, user_id)
    return post


def list_posts(db: Session, user_id: int, skip: int = 0, limit: int = 50) -> list[Post]:
    """Возвращает посты пользователя (новые первыми)."""
    try:
        posts: list[Post] = (
            db.query(Post)
            .filter(Post.user_id == user_id)
            .order_by(Post.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error("[ERROR] Не удалось получить список постов: %s", exc)
        raise _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR, ERR_DB_FETCH, "Не удалось получить данные"
        ) from exc
    logger.info("[INFO] Получено постов: %s (user_id=%s)", len(posts), user_id)
    return posts


def update_post(db: Session, user_id: int, post_id: int, data: PostUpdate) -> Post:
    """Редактирует title и/или content_html своего поста."""
    post: Post = get_post(db, user_id, post_id)

    changes: dict[str, Any] = data.model_dump(exclude_none=True, exclude={"publish", "cover_data_url"})
    if "cover_data_url" in data.model_fields_set:
        post.cover_data_url = data.cover_data_url
    if data.publish is True and post.published_at is None:
        post.published_at = datetime.now(timezone.utc)
    elif data.publish is False:
        post.published_at = None
    for field, value in changes.items():
        setattr(post, field, value)

    _save(db, "обновление поста", post)
    logger.info("[INFO] Обновлён пост id=%s: %s", post_id, list(changes))
    return post


def delete_post(db: Session, user_id: int, post_id: int) -> None:
    """Удаляет свой пост."""
    post: Post = get_post(db, user_id, post_id)
    db.delete(post)
    _save(db, "удаление поста")
    logger.info("[INFO] Удалён пост id=%s (user_id=%s)", post_id, user_id)
