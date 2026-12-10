"""HTTP-маршруты RSS-источников (префикс и теги задаёт router.py)."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Source, User
from app.schemas.source import SourceCreate, SourceRead, SourceUpdate
from app.services import source_service

router: APIRouter = APIRouter()


@router.post("", response_model=SourceRead, status_code=status.HTTP_201_CREATED)
def create_source(
    data: SourceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Source:
    """Добавить RSS/Atom-источник (лента проверяется перед сохранением)."""
    return source_service.create_source(db, current_user.id, data)


@router.get("", response_model=list[SourceRead])
def list_sources(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Source]:
    """Список источников текущего пользователя."""
    return source_service.list_sources(db, current_user.id, skip, limit)


@router.patch("/{source_id}", response_model=SourceRead)
def update_source(
    source_id: int,
    data: SourceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Source:
    """Изменить title или включить/выключить источник (status: active/disabled)."""
    return source_service.update_source(db, current_user.id, source_id, data)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Удалить источник."""
    source_service.delete_source(db, current_user.id, source_id)
