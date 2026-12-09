"""Бизнес-логика ленты новостей: выдача, фильтры, скрытие и возврат новостей (блок 5)."""
import logging

from sqlalchemy import ColumnElement, and_, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import HiddenNews, NewsItem, Source

logger: logging.Logger = logging.getLogger(__name__)


class NewsNotFoundError(Exception):
    """Новость не найдена или принадлежит источнику другого пользователя."""


class SourceNotFoundError(Exception):
    """Источник не найден или принадлежит другому пользователю."""


def _escape_like(value: str) -> str:
    """Экранирует спецсимволы LIKE, чтобы поиск шёл по буквальной строке."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _is_hidden_by(user_id: int) -> ColumnElement[bool]:
    """Условие: новость скрыта пользователем (совпадают user_id, source_id, external_id)."""
    return exists().where(
        HiddenNews.user_id == user_id,
        HiddenNews.source_id == NewsItem.source_id,
        HiddenNews.external_id == NewsItem.external_id,
    )


def _get_user_news(db: Session, user_id: int, news_id: int) -> NewsItem:
    """Возвращает новость, только если её источник принадлежит пользователю."""
    try:
        item: NewsItem | None = db.scalar(
            select(NewsItem)
            .join(Source, Source.id == NewsItem.source_id)
            .where(NewsItem.id == news_id, Source.user_id == user_id)
        )
    except Exception:
        logger.exception("[ERROR] Ошибка получения новости %s пользователя %s", news_id, user_id)
        raise
    if item is None:
        raise NewsNotFoundError(f"Новость {news_id} не найдена")
    logger.info("[INFO] Получена новость id=%s для пользователя id=%s", news_id, user_id)
    return item


def get_news_feed(
    db: Session,
    user_id: int,
    *,
    source_id: int | None,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[NewsItem], int]:
    """Лента новостей пользователя без скрытых записей.

    Новости берутся из источников пользователя, сортируются по дате публикации
    (сначала свежие). Поддерживает фильтр по источнику, поиск по заголовку и
    описанию, пагинацию limit/offset.

    Returns:
        Кортеж (записи страницы, общее число записей с учётом фильтров).

    Raises:
        SourceNotFoundError: если source_id не существует или чужой.
    """
    conditions: list[ColumnElement[bool]] = [
        Source.user_id == user_id,
        ~_is_hidden_by(user_id),
    ]

    if source_id is not None:
        owned: int | None = db.scalar(
            select(Source.id).where(Source.id == source_id, Source.user_id == user_id)
        )
        if owned is None:
            raise SourceNotFoundError(f"Источник {source_id} не найден")
        conditions.append(NewsItem.source_id == source_id)

    term: str = (search or "").strip()
    if term:
        pattern: str = f"%{_escape_like(term)}%"
        conditions.append(
            or_(
                NewsItem.title.ilike(pattern, escape="\\"),
                NewsItem.summary.ilike(pattern, escape="\\"),
            )
        )

    base_filter: ColumnElement[bool] = and_(*conditions)

    total: int = (
        db.scalar(
            select(func.count(NewsItem.id))
            .join(Source, Source.id == NewsItem.source_id)
            .where(base_filter)
        )
        or 0
    )
    items: list[NewsItem] = list(
        db.scalars(
            select(NewsItem)
            .join(Source, Source.id == NewsItem.source_id)
            .where(base_filter)
            .order_by(NewsItem.published_at.desc(), NewsItem.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    logger.info("[INFO] Загружена лента новостей пользователя id=%s: %s записей из %s", user_id, len(items), total)
    return items, total


def get_hidden_news(
    db: Session, user_id: int, *, limit: int, offset: int
) -> tuple[list[NewsItem], int]:
    """Список новостей, скрытых пользователем (чтобы можно было вернуть их в ленту).

    Сортировка: сначала недавно скрытые.
    """
    join_hidden: ColumnElement[bool] = and_(
        HiddenNews.user_id == user_id,
        HiddenNews.source_id == NewsItem.source_id,
        HiddenNews.external_id == NewsItem.external_id,
    )
    total: int = (
        db.scalar(
            select(func.count(NewsItem.id))
            .join(Source, Source.id == NewsItem.source_id)
            .join(HiddenNews, join_hidden)
            .where(Source.user_id == user_id)
        )
        or 0
    )
    items: list[NewsItem] = list(
        db.scalars(
            select(NewsItem)
            .join(Source, Source.id == NewsItem.source_id)
            .join(HiddenNews, join_hidden)
            .where(Source.user_id == user_id)
            .order_by(HiddenNews.hidden_at.desc(), NewsItem.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    logger.info("[INFO] Загружены скрытые новости пользователя id=%s: %s записей из %s", user_id, len(items), total)
    return items, total


def hide_news(db: Session, user_id: int, news_id: int) -> None:
    """Скрывает новость для пользователя. Повторный вызов дубликатов не создаёт.

    Raises:
        NewsNotFoundError: новость не найдена или чужая.
    """
    item: NewsItem = _get_user_news(db, user_id, news_id)

    already_hidden: int | None = db.scalar(
        select(HiddenNews.id).where(
            HiddenNews.user_id == user_id,
            HiddenNews.source_id == item.source_id,
            HiddenNews.external_id == item.external_id,
        )
    )
    if already_hidden is not None:
        return

    try:
        # SAVEPOINT: при гонке двух запросов уникальный индекс не даст создать дубль,
        # а внешняя транзакция останется рабочей.
        with db.begin_nested():
            db.add(
                HiddenNews(
                    user_id=user_id,
                    source_id=item.source_id,
                    external_id=item.external_id,
                )
            )
        db.commit()
        logger.info("[INFO] Новость id=%s скрыта пользователем id=%s", news_id, user_id)
    except IntegrityError:
        # Конкурирующий запрос мог создать эту же запись между SELECT и INSERT.
        logger.info("[INFO] Новость id=%s уже скрыта пользователем id=%s", news_id, user_id)
    except Exception:
        logger.exception("[ERROR] Не удалось скрыть новость id=%s для пользователя id=%s", news_id, user_id)
        db.rollback()
        raise


def unhide_news(db: Session, user_id: int, news_id: int) -> None:
    """Возвращает скрытую новость в ленту. Если новость не скрыта — ничего не делает.

    Raises:
        NewsNotFoundError: новость не найдена или чужая.
    """
    item: NewsItem = _get_user_news(db, user_id, news_id)

    hidden_rows = db.scalars(
        select(HiddenNews).where(
            HiddenNews.user_id == user_id,
            HiddenNews.source_id == item.source_id,
            HiddenNews.external_id == item.external_id,
        )
    ).all()
    try:
        for row in hidden_rows:
            db.delete(row)
        db.commit()
        logger.info("[INFO] Новость id=%s восстановлена пользователем id=%s", news_id, user_id)
    except Exception:
        logger.exception("[ERROR] Не удалось восстановить новость id=%s для пользователя id=%s", news_id, user_id)
        db.rollback()
        raise
