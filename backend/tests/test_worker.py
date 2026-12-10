"""Юнит-тесты фонового RSS-воркера (app.worker) с заглушками БД, Redis и парсера."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import importlib
import sys
import threading
from types import ModuleType, SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.exc import OperationalError, SQLAlchemyError


def _ensure_contract_stubs() -> None:
    """Регистрирует временные заглушки в sys.modules, если блоки 1 и 3 ещё не влиты.

    Заглушки создаются только в памяти процесса pytest и не затрагивают файлы проекта.
    Если реальные модули уже существуют в репозитории, используются они.
    """
    # Заглушка app.db.session (блок 1)
    try:
        importlib.import_module("app.db.session")
    except ModuleNotFoundError:
        session_mod: ModuleType = ModuleType("app.db.session")
        session_mod.SessionLocal = MagicMock()  # type: ignore[attr-defined]
        sys.modules["app.db.session"] = session_mod

    # Заглушка app.models.Source (блок 1)
    models_mod: ModuleType = importlib.import_module("app.models")
    if not hasattr(models_mod, "Source"):
        class _StubSource:
            """Минимальная заглушка ORM-модели Source для изолированных тестов."""

            status: Any = "active"

        models_mod.Source = _StubSource  # type: ignore[attr-defined]

    # Заглушка app.services.redis_client (блок 3)
    try:
        importlib.import_module("app.services.redis_client")
    except ModuleNotFoundError:
        redis_mod: ModuleType = ModuleType("app.services.redis_client")
        redis_mod.acquire_lock = lambda key, ttl: True  # type: ignore[attr-defined]
        redis_mod.release_lock = lambda key: None  # type: ignore[attr-defined]
        redis_mod.get_poll_state = lambda source_id: None  # type: ignore[attr-defined]
        redis_mod.set_poll_state = lambda source_id, state, ttl: None  # type: ignore[attr-defined]
        sys.modules["app.services.redis_client"] = redis_mod

    # Заглушка app.services.rss_parser (блок 3)
    try:
        importlib.import_module("app.services.rss_parser")
    except ModuleNotFoundError:
        parser_mod: ModuleType = ModuleType("app.services.rss_parser")

        class _StubFeedError(Exception):
            """Заглушка исключения FeedError по контракту блока 3."""

        @dataclass
        class _StubParsedItem:
            """Заглушка dataclass ParsedItem по контракту блока 3."""

            title: str
            link: str
            description: str
            published_at: Optional[datetime]
            guid: str

        parser_mod.FeedError = _StubFeedError  # type: ignore[attr-defined]
        parser_mod.ParsedItem = _StubParsedItem  # type: ignore[attr-defined]
        parser_mod.fetch_and_parse = lambda url, timeout=10: []  # type: ignore[attr-defined]
        parser_mod.save_new_items = lambda db, source_id, items: 0  # type: ignore[attr-defined]
        sys.modules["app.services.rss_parser"] = parser_mod


_ensure_contract_stubs()

from app import worker  # noqa: E402


def _make_source(
    source_id: int = 1,
    url: str = "https://example.com/rss.xml",
    status: str = "active",
) -> SimpleNamespace:
    """Создаёт упрощённый объект источника, совместимый с ORM-моделью Source."""
    return SimpleNamespace(id=source_id, url=url, status=status, last_parsed_at=None)


def test_process_source_success_updates_state_and_releases_lock() -> None:
    """Успешный опрос источника сохраняет новости, обновляет кэш и освобождает блокировку."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=7, url="https://news.test/feed")
    parsed_items: list[Any] = [MagicMock(), MagicMock()]

    with (
        patch.object(worker, "acquire_lock", return_value=True) as mock_acquire,
        patch.object(worker, "release_lock") as mock_release,
        patch.object(
            worker,
            "get_poll_state",
            return_value={"last_polled_at": "2026-12-08T00:00:00+00:00"},
        ) as mock_get_state,
        patch.object(worker, "set_poll_state") as mock_set_state,
        patch.object(worker, "fetch_and_parse", return_value=parsed_items) as mock_fetch,
        patch.object(worker, "save_new_items", return_value=2) as mock_save,
    ):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 2
    assert had_error is False
    assert source.last_parsed_at is not None
    mock_acquire.assert_called_once_with("rss:poll:lock:7", worker.LOCK_TTL_SECONDS)
    mock_get_state.assert_called_once_with(7)
    mock_fetch.assert_called_once_with("https://news.test/feed", timeout=worker.FETCH_TIMEOUT_SECONDS)
    mock_save.assert_called_once_with(db, 7, parsed_items)
    db.commit.assert_called_once()
    mock_set_state.assert_called_once()
    saved_state: dict[str, Any] = mock_set_state.call_args.args[1]
    assert saved_state["status"] == "ok"
    assert saved_state["new_items"] == 2
    assert saved_state["fetched_items"] == 2
    mock_release.assert_called_once_with("rss:poll:lock:7")


def test_process_source_skips_when_lock_already_taken() -> None:
    """Если блокировка занята другим воркером, источник пропускается без парсинга."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=10)

    with (
        patch.object(worker, "acquire_lock", return_value=False),
        patch.object(worker, "release_lock") as mock_release,
        patch.object(worker, "fetch_and_parse") as mock_fetch,
        patch.object(worker, "save_new_items") as mock_save,
    ):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 0
    assert had_error is False
    mock_fetch.assert_not_called()
    mock_save.assert_not_called()
    mock_release.assert_not_called()


def test_process_source_handles_acquire_lock_exception() -> None:
    """Сбой Redis при захвате блокировки не роняет воркер и фиксирует ошибку."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=11)

    with patch.object(worker, "acquire_lock", side_effect=RuntimeError("redis down")):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 0
    assert had_error is True


def test_process_source_handles_feed_error_and_releases_lock() -> None:
    """FeedError логируется, сохраняется в poll_state и гарантированно освобождает блокировку."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=12)

    with (
        patch.object(worker, "acquire_lock", return_value=True),
        patch.object(worker, "release_lock") as mock_release,
        patch.object(worker, "get_poll_state", return_value=None),
        patch.object(worker, "set_poll_state") as mock_set_state,
        patch.object(worker, "fetch_and_parse", side_effect=worker.FeedError("broken xml")),
    ):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 0
    assert had_error is True
    assert mock_set_state.call_args.args[1]["status"] == "error"
    mock_release.assert_called_once_with("rss:poll:lock:12")


def test_process_source_handles_unexpected_fetch_error() -> None:
    """Непредвиденная ошибка сети при загрузке ленты не ломает цикл и снимает блокировку."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=13)

    with (
        patch.object(worker, "acquire_lock", return_value=True),
        patch.object(worker, "release_lock") as mock_release,
        patch.object(worker, "get_poll_state", return_value=None),
        patch.object(worker, "set_poll_state") as mock_set_state,
        patch.object(worker, "fetch_and_parse", side_effect=TimeoutError("timeout")),
    ):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 0
    assert had_error is True
    assert mock_set_state.call_args.args[1]["status"] == "error"
    mock_release.assert_called_once_with("rss:poll:lock:13")


def test_process_source_handles_db_error_with_rollback() -> None:
    """Ошибка SQLAlchemy при сохранении новостей вызывает rollback и освобождает блокировку."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=14)

    with (
        patch.object(worker, "acquire_lock", return_value=True),
        patch.object(worker, "release_lock") as mock_release,
        patch.object(worker, "get_poll_state", return_value=None),
        patch.object(worker, "set_poll_state") as mock_set_state,
        patch.object(worker, "fetch_and_parse", return_value=[MagicMock()]),
        patch.object(worker, "save_new_items", side_effect=SQLAlchemyError("db fail")),
    ):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 0
    assert had_error is True
    db.rollback.assert_called_once()
    assert mock_set_state.call_args.args[1]["status"] == "error"
    mock_release.assert_called_once_with("rss:poll:lock:14")


def test_process_source_handles_generic_save_error_and_redis_failures() -> None:
    """Ошибки Redis при чтении/записи состояния и освобождении lock не роняют обработку."""
    db: MagicMock = MagicMock()
    source: SimpleNamespace = _make_source(source_id=15)

    with (
        patch.object(worker, "acquire_lock", return_value=True),
        patch.object(worker, "release_lock", side_effect=RuntimeError("unlock fail")),
        patch.object(worker, "get_poll_state", side_effect=RuntimeError("get fail")),
        patch.object(worker, "set_poll_state", side_effect=RuntimeError("set fail")),
        patch.object(worker, "fetch_and_parse", return_value=[MagicMock()]),
        patch.object(worker, "save_new_items", side_effect=ValueError("bad item")),
    ):
        new_count: int
        had_error: bool
        new_count, had_error = worker.process_source(db, source)

    assert new_count == 0
    assert had_error is True
    db.rollback.assert_called_once()


def test_run_poll_cycle_isolates_source_failures() -> None:
    """Сбой одного источника в цикле не останавливает опрос остальных активных источников."""
    src_fail: SimpleNamespace = _make_source(source_id=1, url="https://bad.test/rss")
    src_ok: SimpleNamespace = _make_source(source_id=2, url="https://good.test/rss")
    src_crash: SimpleNamespace = _make_source(source_id=3, url="https://crash.test/rss")

    db: MagicMock = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [src_fail, src_ok, src_crash]

    with (
        patch.object(worker, "SessionLocal", return_value=db),
        patch.object(
            worker,
            "process_source",
            side_effect=[(0, True), (5, False), RuntimeError("unexpected")],
        ) as mock_process,
    ):
        summary: dict[str, int] = worker.run_poll_cycle()

    assert summary == {"sources": 3, "new_items": 5, "errors": 2}
    assert mock_process.call_count == 3
    db.close.assert_called_once()


def test_run_poll_cycle_handles_db_connection_and_query_errors() -> None:
    """Ошибки подключения к БД и выборки источников корректно перехватываются."""
    op_error: OperationalError = OperationalError("SELECT 1", {}, Exception("conn refused"))
    with patch.object(worker, "SessionLocal", side_effect=op_error):
        summary_conn: dict[str, int] = worker.run_poll_cycle()
    assert summary_conn["errors"] == 1

    db: MagicMock = MagicMock()
    db.query.side_effect = SQLAlchemyError("query failed")
    db.close.side_effect = RuntimeError("close failed")
    with patch.object(worker, "SessionLocal", return_value=db):
        summary_query: dict[str, int] = worker.run_poll_cycle()
    assert summary_query["errors"] == 1

    with patch.object(worker, "SessionLocal", side_effect=RuntimeError("boom")):
        summary_generic: dict[str, int] = worker.run_poll_cycle()
    assert summary_generic["errors"] == 1


def test_run_worker_respects_max_cycles_and_survives_cycle_crash() -> None:
    """Воркер продолжает работу после необработанного сбоя цикла и останавливается по лимиту."""
    stop_event: threading.Event = threading.Event()

    with (
        patch.object(worker, "run_poll_cycle", side_effect=[RuntimeError("boom"), {"sources": 0, "new_items": 0, "errors": 0}]) as mock_cycle,
        patch.object(stop_event, "wait", return_value=False) as mock_wait,
    ):
        worker.run_worker(stop_event=stop_event, max_cycles=2)

    assert mock_cycle.call_count == 2
    mock_wait.assert_called_once_with(timeout=max(int(worker.settings.RSS_POLL_INTERVAL_SECONDS), 1))


def test_main_registers_signals_and_runs_worker() -> None:
    """Точка входа main настраивает логирование, регистрирует сигналы и запускает run_worker."""
    with (
        patch.object(worker, "_configure_logging") as mock_log,
        patch.object(worker.signal, "signal") as mock_signal,
        patch.object(worker, "run_worker") as mock_run_worker,
    ):
        worker.main()

    mock_log.assert_called_once()
    assert mock_signal.call_count == 2
    mock_run_worker.assert_called_once()
    # Проверяем работу обработчика сигнала завершения
    handler: Any = mock_signal.call_args_list[0].args[1]
    stop_event: threading.Event = mock_run_worker.call_args.kwargs["stop_event"]
    assert not stop_event.is_set()
    handler(15, None)
    assert stop_event.is_set()
