"""HTTP-слой ленты новостей (блок 5). Вся логика и запросы — в services/news_service.py.

Роутер без префикса и тегов: их задаёт api/v1/router.py (блок 6), ожидается prefix="/news".
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.news import NewsItemOut, NewsListOut
from app.services import news_service
from app.services.news_service import NewsNotFoundError, SourceNotFoundError

router = APIRouter()
logger: logging.Logger = logging.getLogger(__name__)


@router.get("", response_model=NewsListOut)
def list_news(
    source_id: int | None = Query(None, ge=1, description="Фильтр по источнику"),
    search: str | None = Query(None, max_length=200, description="Поиск по заголовку и описанию"),
    limit: int = Query(20, ge=1, le=100, description="Размер страницы"),
    offset: int = Query(0, ge=0, description="Смещение"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NewsListOut:
    """Лента новостей текущего пользователя (свежие первыми), без скрытых записей."""
    try:
        items, total = news_service.get_news_feed(
            db,
            current_user.id,
            source_id=source_id,
            search=search,
            limit=limit,
            offset=offset,
        )
    except SourceNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("[ERROR] Не удалось получить ленту новостей пользователя %s", current_user.id)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Не удалось получить ленту новостей") from exc
    return NewsListOut(
        items=[NewsItemOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/hidden", response_model=NewsListOut)
def list_hidden_news(
    limit: int = Query(20, ge=1, le=100, description="Размер страницы"),
    offset: int = Query(0, ge=0, description="Смещение"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NewsListOut:
    """Новости, скрытые текущим пользователем (чтобы вернуть их в ленту)."""
    try:
        items, total = news_service.get_hidden_news(
            db, current_user.id, limit=limit, offset=offset
        )
    except Exception as exc:
        logger.exception("[ERROR] Не удалось получить скрытые новости пользователя %s", current_user.id)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Не удалось получить скрытые новости") from exc
    return NewsListOut(
        items=[NewsItemOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/{news_id}/hide", status_code=status.HTTP_204_NO_CONTENT)
def hide_news(
    news_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Скрыть новость из ленты текущего пользователя (повторный вызов безопасен)."""
    try:
        news_service.hide_news(db, current_user.id, news_id)
    except NewsNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("[ERROR] Не удалось скрыть новость %s для пользователя %s", news_id, current_user.id)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Не удалось скрыть новость") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{news_id}/hide", status_code=status.HTTP_204_NO_CONTENT)
def unhide_news(
    news_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Вернуть скрытую новость в ленту текущего пользователя."""
    try:
        news_service.unhide_news(db, current_user.id, news_id)
    except NewsNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("[ERROR] Не удалось восстановить новость %s для пользователя %s", news_id, current_user.id)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Не удалось восстановить новость") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
