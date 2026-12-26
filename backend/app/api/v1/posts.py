"""HTTP-маршруты пользовательских постов (префикс и теги задаёт router.py)."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Post, User
from app.schemas.post import PostCreate, PostRead, PostUpdate
from app.services import post_service

router: APIRouter = APIRouter()


@router.post("", response_model=PostRead, status_code=status.HTTP_201_CREATED)
def create_post(
    data: PostCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Post:
    """Создать пост."""
    if data.publish and current_user.role != "admin":
        raise HTTPException(403, detail="Только модератор может публиковать новости")
    return post_service.create_post(db, current_user.id, data)


@router.get("", response_model=list[PostRead])
def list_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Post]:
    """Список своих постов."""
    return post_service.list_posts(db, current_user.id, skip, limit)


@router.get("/{post_id}", response_model=PostRead)
def get_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Post:
    """Получить свой пост по id."""
    return post_service.get_post(db, current_user.id, post_id)


@router.patch("/{post_id}", response_model=PostRead)
def update_post(
    post_id: int,
    data: PostUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Post:
    """Отредактировать свой пост."""
    if data.publish and current_user.role != "admin":
        raise HTTPException(403, detail="Только модератор может публиковать новости")
    return post_service.update_post(db, current_user.id, post_id, data)


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Удалить свой пост."""
    post_service.delete_post(db, current_user.id, post_id)
