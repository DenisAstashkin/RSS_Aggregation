"""Юнит-тесты source_service (БД и сеть замоканы)."""
from typing import Optional
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.schemas.source import SourceCreate, SourceUpdate
from app.services import source_service
from app.services.rss_parser import FeedError

USER_ID: int = 1
URL: str = "https://example.com/feed.xml"


def make_db(first: Optional[object] = None) -> MagicMock:
    """Мок сессии: query().filter().first() возвращает first."""
    db: MagicMock = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = first
    return db


def test_create_source_ok() -> None:
    db: MagicMock = make_db(first=None)
    with patch.object(source_service, "validate_feed") as vf:
        source_service.create_source(db, USER_ID, SourceCreate(url=URL))
    vf.assert_called_once_with(URL)
    db.add.assert_called_once()
    db.commit.assert_called_once()


def test_create_source_duplicate_skips_validation() -> None:
    db: MagicMock = make_db(first=MagicMock())
    with patch.object(source_service, "validate_feed") as vf, pytest.raises(HTTPException) as e:
        source_service.create_source(db, USER_ID, SourceCreate(url=URL))
    assert e.value.status_code == 409
    vf.assert_not_called()


def test_create_source_invalid_feed() -> None:
    db: MagicMock = make_db(first=None)
    with patch.object(source_service, "validate_feed", side_effect=FeedError("bad")):
        with pytest.raises(HTTPException) as e:
            source_service.create_source(db, USER_ID, SourceCreate(url=URL))
    assert e.value.status_code == 422
    assert e.value.detail["code"] == 1002
    db.add.assert_not_called()


def test_create_source_unexpected_error() -> None:
    db: MagicMock = make_db(first=None)
    with patch.object(source_service, "validate_feed", side_effect=RuntimeError("boom")):
        with pytest.raises(HTTPException) as e:
            source_service.create_source(db, USER_ID, SourceCreate(url=URL))
    assert e.value.status_code == 502
    assert e.value.detail["code"] == 1001


def test_create_source_commit_error_rolls_back() -> None:
    db: MagicMock = make_db(first=None)
    db.commit.side_effect = SQLAlchemyError("fail")
    with patch.object(source_service, "validate_feed"), pytest.raises(HTTPException) as e:
        source_service.create_source(db, USER_ID, SourceCreate(url=URL))
    assert e.value.detail["code"] == 2002
    db.rollback.assert_called_once()


def test_commit_integrity_error_409() -> None:
    db: MagicMock = MagicMock()
    db.commit.side_effect = IntegrityError("s", {}, Exception())
    with pytest.raises(HTTPException) as e:
        source_service._save(db, "test")
    assert e.value.status_code == 409


def test_update_foreign_source_404() -> None:
    db: MagicMock = make_db(first=None)
    with pytest.raises(HTTPException) as e:
        source_service.update_source(db, USER_ID, 5, SourceUpdate(status="disabled"))
    assert e.value.status_code == 404


def test_update_toggle_active() -> None:
    src: MagicMock = MagicMock(status="active")
    db: MagicMock = make_db(first=src)
    source_service.update_source(db, USER_ID, 1, SourceUpdate(status="disabled"))
    assert src.status == "disabled"


def test_delete_source() -> None:
    src: MagicMock = MagicMock()
    db: MagicMock = make_db(first=src)
    source_service.delete_source(db, USER_ID, 1)
    db.delete.assert_called_once_with(src)


def test_get_owned_source_db_error() -> None:
    db: MagicMock = MagicMock()
    db.query.side_effect = SQLAlchemyError("fail")
    with pytest.raises(HTTPException) as e:
        source_service._get_owned_source(db, USER_ID, 1)
    assert e.value.detail["code"] == 2003


def test_list_sources() -> None:
    db: MagicMock = MagicMock()
    chain: MagicMock = db.query.return_value.filter.return_value.order_by.return_value
    chain.offset.return_value.limit.return_value.all.return_value = [MagicMock()]
    assert len(source_service.list_sources(db, USER_ID)) == 1


def test_list_sources_db_error() -> None:
    db: MagicMock = MagicMock()
    db.query.side_effect = SQLAlchemyError("fail")
    with pytest.raises(HTTPException) as e:
        source_service.list_sources(db, USER_ID)
    assert e.value.detail["code"] == 2003


def test_schema_rejects_bad_url_and_empty_patch() -> None:
    with pytest.raises(ValueError):
        SourceCreate(url="not-a-url")
    with pytest.raises(ValueError):
        SourceUpdate()
    with pytest.raises(ValueError):
        SourceUpdate(status="inactive")


def test_create_source_duplicate_check_db_error() -> None:
    db: MagicMock = MagicMock()
    db.query.side_effect = SQLAlchemyError("fail")
    with pytest.raises(HTTPException) as e:
        source_service.create_source(db, USER_ID, SourceCreate(url=URL))
    assert e.value.detail["code"] == 2003


def test_error_is_not_a_user_settable_status() -> None:
    with pytest.raises(ValueError):
        SourceUpdate(status="error")
