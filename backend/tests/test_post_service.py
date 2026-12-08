"""Юнит-тесты post_service (БД замокана)."""
from typing import Optional
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.schemas.post import PostCreate, PostUpdate
from app.services import post_service

USER_ID: int = 1


def make_db(first: Optional[object] = None) -> MagicMock:
    """Мок сессии: query().filter().first() возвращает first."""
    db: MagicMock = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = first
    return db


def test_create_post() -> None:
    db: MagicMock = MagicMock()
    post_service.create_post(db, USER_ID, PostCreate(title="t", content_html="c"))
    db.add.assert_called_once()
    db.commit.assert_called_once()


def test_create_post_commit_error() -> None:
    db: MagicMock = MagicMock()
    db.commit.side_effect = SQLAlchemyError("fail")
    with pytest.raises(HTTPException) as e:
        post_service.create_post(db, USER_ID, PostCreate(title="t", content_html="c"))
    assert e.value.detail["code"] == 2002
    db.rollback.assert_called_once()


def test_commit_integrity_error_409() -> None:
    db: MagicMock = MagicMock()
    db.commit.side_effect = IntegrityError("s", {}, Exception())
    with pytest.raises(HTTPException) as e:
        post_service._save(db, "test")
    assert e.value.status_code == 409


def test_get_foreign_post_404() -> None:
    with pytest.raises(HTTPException) as e:
        post_service.get_post(make_db(first=None), USER_ID, 3)
    assert e.value.status_code == 404


def test_get_post_db_error() -> None:
    db: MagicMock = MagicMock()
    db.query.side_effect = SQLAlchemyError("fail")
    with pytest.raises(HTTPException) as e:
        post_service.get_post(db, USER_ID, 1)
    assert e.value.detail["code"] == 2003


def test_update_post() -> None:
    post: MagicMock = MagicMock(title="old", content_html="c")
    post_service.update_post(make_db(first=post), USER_ID, 1, PostUpdate(title="new"))
    assert post.title == "new"
    assert post.content_html == "c"


def test_delete_post() -> None:
    post: MagicMock = MagicMock()
    db: MagicMock = make_db(first=post)
    post_service.delete_post(db, USER_ID, 1)
    db.delete.assert_called_once_with(post)


def test_list_posts() -> None:
    db: MagicMock = MagicMock()
    chain: MagicMock = db.query.return_value.filter.return_value.order_by.return_value
    chain.offset.return_value.limit.return_value.all.return_value = [MagicMock()]
    assert len(post_service.list_posts(db, USER_ID)) == 1


def test_list_posts_db_error() -> None:
    db: MagicMock = MagicMock()
    db.query.side_effect = SQLAlchemyError("fail")
    with pytest.raises(HTTPException) as e:
        post_service.list_posts(db, USER_ID)
    assert e.value.detail["code"] == 2003


def test_schema_rejects_empty() -> None:
    with pytest.raises(ValueError):
        PostCreate(title="", content_html="c")
    with pytest.raises(ValueError):
        PostUpdate()
