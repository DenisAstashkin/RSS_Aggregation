"""Фоновый воркер для периодического опроса активных RSS/Atom-источников."""
from __future__ import annotations

from datetime import datetime, timezone
import logging
import signal
import threading
from types import FrameType
from typing import Any, Optional

from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Source
from app.services.redis_client import (
    acquire_lock,
    get_poll_state,
    release_lock,
    set_poll_state,
)
from app.services.rss_parser import FeedError, ParsedItem, fetch_and_parse, save_new_items

logger: logging.Logger = logging.getLogger(__name__)

# Шаблон ключа распределённой блокировки в Redis для исключения одновременного опроса одного источника
LOCK_KEY_TEMPLATE: str = "rss:poll:lock:{source_id}"

# Время жизни блокировки в секундах (освобождается досрочно в блоке finally)
LOCK_TTL_SECONDS: int = 120

# Таймаут HTTP-запроса при загрузке RSS/Atom-ленты в секундах
FETCH_TIMEOUT_SECONDS: int = 10

# Коды ошибок из протокола разработки проекта
ERR_REMOTE_UNAVAILABLE: int = 1001
ERR_INVALID_DATA: int = 1002
ERR_DB_CONNECTION: int = 2001
ERR_DB_TRANSACTION: int = 2002
ERR_DB_FETCH: int = 2003


def _get_poll_state_ttl() -> int:
    """Вычисляет TTL кэша состояния опроса в Redis на основе интервала воркера.

    Returns:
        int: время жизни состояния опроса в секундах (не менее 600 секунд).
    """
    # Храним состояние не меньше двух циклов опроса, чтобы кэш не истекал между проходами
    calculated_ttl: int = int(settings.RSS_POLL_INTERVAL_SECONDS) * 2
    return max(calculated_ttl, 600)


def _safe_set_poll_state(source_id: int, state: dict[str, Any]) -> None:
    """Безопасно сохраняет состояние опроса источника в Redis.

    Сбой Redis логируется и не прерывает работу основного цикла воркера.

    Args:
        source_id: идентификатор RSS-источника.
        state: словарь с метаданными последнего опроса.
    """
    state_ttl: int = _get_poll_state_ttl()
    try:
        set_poll_state(source_id, state, state_ttl)
        logger.info(
            "[INFO] Состояние опроса для источника id=%s сохранено в Redis (status=%s)",
            source_id,
            state.get("status"),
        )
    except Exception as exc:
        logger.error(
            "[ERROR] [%d] Не удалось сохранить состояние опроса источника id=%s в Redis: %s",
            ERR_REMOTE_UNAVAILABLE,
            source_id,
            exc,
            exc_info=True,
        )
    finally:
        logger.debug("Завершена попытка записи состояния опроса источника id=%s", source_id)


def _safe_get_poll_state(source_id: int) -> Optional[dict[str, Any]]:
    """Безопасно читает предыдущее состояние опроса источника из Redis.

    Args:
        source_id: идентификатор RSS-источника.

    Returns:
        Optional[dict[str, Any]]: словарь состояния опроса или None при отсутствии/ошибке.
    """
    prev_state: Optional[dict[str, Any]] = None
    try:
        prev_state = get_poll_state(source_id)
        logger.info(
            "[INFO] Получено предыдущее состояние опроса источника id=%s из Redis: %s",
            source_id,
            "найдено" if prev_state is not None else "отсутствует",
        )
    except Exception as exc:
        logger.error(
            "[ERROR] [%d] Не удалось получить состояние опроса источника id=%s из Redis: %s",
            ERR_REMOTE_UNAVAILABLE,
            source_id,
            exc,
            exc_info=True,
        )
    finally:
        logger.debug("Завершена попытка чтения состояния опроса источника id=%s", source_id)
    return prev_state


class PollBusy(Exception):
    """Another worker holds the source lock (or cache is unavailable)."""


def process_source(db: Session, source: Source, *, manual: bool = False) -> tuple[int, bool]:
    """Опрашивает один активный RSS/Atom-источник с блокировкой через Redis.

    Блокировка гарантирует, что два экземпляра воркера не опрашивают один
    источник одновременно. Все сетевые и БД-исключения перехватываются,
    чтобы сбой одного источника не останавливал обработку остальных.

    Args:
        db: активная сессия SQLAlchemy.
        source: ORM-модель опрашиваемого источника.

    Returns:
        tuple[int, bool]: кортеж (количество_новых_записей, флаг_ошибки).
    """
    source_id: int = int(source.id)
    source_url: str = str(source.url)
    lock_key: str = LOCK_KEY_TEMPLATE.format(source_id=source_id)
    lock_acquired: bool = False
    new_items_count: int = 0
    had_error: bool = False

    # Пытаемся захватить распределённую блокировку в Redis до начала парсинга
    try:
        lock_acquired = acquire_lock(lock_key, LOCK_TTL_SECONDS)
    except Exception as exc:
        logger.error(
            "[ERROR] [%d] Ошибка Redis при захвате блокировки '%s': %s",
            ERR_REMOTE_UNAVAILABLE,
            lock_key,
            exc,
            exc_info=True,
        )
        return 0, True

    if not lock_acquired:
        if manual:
            raise PollBusy()
        logger.info(
            "[INFO] Источник id=%s пропущен: блокировка '%s' уже занята или Redis недоступен",
            source_id,
            lock_key,
        )
        return 0, False

    logger.info("[INFO] Захвачена блокировка '%s' для источника id=%s", lock_key, source_id)

    try:
        # Читаем предыдущее состояние опроса из Redis для журналирования и метаданных
        prev_state: Optional[dict[str, Any]] = _safe_get_poll_state(source_id)
        previous_polled_at: Optional[str] = (
            prev_state.get("last_polled_at") if isinstance(prev_state, dict) else None
        )

        # Загружаем и парсим RSS/Atom-ленту через контрактный сервис rss_parser
        try:
            items: list[ParsedItem] = fetch_and_parse(source_url, timeout=FETCH_TIMEOUT_SECONDS)
            logger.info(
                "[INFO] Загружено %d записей из источника id=%s",
                len(items),
                source_id,
            )
        except FeedError as exc:
            had_error = True
            logger.error(
                "[ERROR] [%d] Ошибка парсинга ленты источника id=%s: %s",
                ERR_INVALID_DATA,
                source_id,
                type(exc).__name__,
            )
            error_state: dict[str, Any] = {
                "status": "error",
                "last_polled_at": datetime.now(timezone.utc).isoformat(),
                "previous_polled_at": previous_polled_at,
                "new_items": 0,
                "last_error": str(exc),
            }
            _safe_set_poll_state(source_id, error_state)
            return 0, True
        except Exception as exc:
            had_error = True
            logger.error(
                "[ERROR] [%d] Непредвиденная ошибка загрузки источника id=%s: %s",
                ERR_REMOTE_UNAVAILABLE,
                source_id,
                type(exc).__name__,
            )
            unexpected_state: dict[str, Any] = {
                "status": "error",
                "last_polled_at": datetime.now(timezone.utc).isoformat(),
                "previous_polled_at": previous_polled_at,
                "new_items": 0,
                "last_error": str(exc),
            }
            _safe_set_poll_state(source_id, unexpected_state)
            return 0, True

        # Сохраняем новые записи в БД и обновляем время последнего успешного опроса источника
        polled_at: datetime = datetime.now(timezone.utc)
        try:
            new_items_count = save_new_items(db, source_id, items)
            source.last_parsed_at = polled_at
            source.last_poll_failed = False
            db.commit()
            logger.info(
                "[INFO] Сохранено %d новых записей для источника id=%s",
                new_items_count,
                source_id,
            )
        except SQLAlchemyError as exc:
            had_error = True
            # Откатываем незавершённую транзакцию, чтобы сессия оставалась рабочей для следующих источников
            db.rollback()
            logger.error(
                "[ERROR] [%d] Ошибка БД при сохранении новостей источника id=%s: %s",
                ERR_DB_TRANSACTION,
                source_id,
                exc,
                exc_info=True,
            )
            db_error_state: dict[str, Any] = {
                "status": "error",
                "last_polled_at": polled_at.isoformat(),
                "previous_polled_at": previous_polled_at,
                "new_items": 0,
                "last_error": str(exc),
            }
            _safe_set_poll_state(source_id, db_error_state)
            return 0, True
        except Exception as exc:
            had_error = True
            db.rollback()
            logger.error(
                "[ERROR] [%d] Непредвиденная ошибка при сохранении новостей источника id=%s: %s",
                ERR_DB_TRANSACTION,
                source_id,
                exc,
                exc_info=True,
            )
            generic_db_state: dict[str, Any] = {
                "status": "error",
                "last_polled_at": polled_at.isoformat(),
                "previous_polled_at": previous_polled_at,
                "new_items": 0,
                "last_error": str(exc),
            }
            _safe_set_poll_state(source_id, generic_db_state)
            return 0, True

        # Фиксируем успешное состояние опроса в кэше Redis
        success_state: dict[str, Any] = {
            "status": "ok",
            "last_polled_at": polled_at.isoformat(),
            "previous_polled_at": previous_polled_at,
            "fetched_items": len(items),
            "new_items": new_items_count,
            "last_error": None,
        }
        _safe_set_poll_state(source_id, success_state)
        return new_items_count, had_error
    finally:
        if had_error and isinstance(source, Source):
            try:
                source.last_poll_failed = True
                db.commit()
            except SQLAlchemyError:
                db.rollback()
        # Гарантированно освобождаем блокировку Redis вне зависимости от исхода обработки
        try:
            release_lock(lock_key)
            logger.info("[INFO] Блокировка '%s' освобождена для источника id=%s", lock_key, source_id)
        except Exception as exc:
            logger.error(
                "[ERROR] [%d] Не удалось освободить блокировку '%s': %s",
                ERR_REMOTE_UNAVAILABLE,
                lock_key,
                exc,
                exc_info=True,
            )


def run_poll_cycle() -> dict[str, int]:
    """Выполняет один полный цикл опроса всех активных RSS-источников.

    Открывает изолированную сессию БД, загружает список источников со статусом
    'active', обрабатывает каждый источник независимо и закрывает сессию.

    Returns:
        dict[str, int]: сводная статистика цикла (sources, new_items, errors).
    """
    summary: dict[str, int] = {"sources": 0, "new_items": 0, "errors": 0}
    db: Optional[Session] = None

    try:
        # Открываем новую сессию БД на время текущего цикла опроса
        db = SessionLocal()
        logger.info("[INFO] Сессия БД для цикла опроса RSS открыта")

        # Выбираем только активные источники (status == 'active')
        active_sources: list[Source] = (
            db.query(Source).filter(Source.status == "active").all()
        )
        summary["sources"] = len(active_sources)
        logger.info(
            "[INFO] Получено активных RSS-источников для опроса: %d",
            len(active_sources),
        )

        # Обрабатываем каждый источник в отдельном try/except для полной изоляции сбоев
        for source in active_sources:
            try:
                added_count: int
                had_error: bool
                added_count, had_error = process_source(db, source)
                summary["new_items"] += added_count
                if had_error:
                    summary["errors"] += 1
            except Exception as exc:
                summary["errors"] += 1
                logger.error(
                    "[ERROR] [%d] Необработанная ошибка при обработке источника id=%s: %s",
                    ERR_REMOTE_UNAVAILABLE,
                    getattr(source, "id", "unknown"),
                    exc,
                    exc_info=True,
                )
    except OperationalError as exc:
        summary["errors"] += 1
        logger.error(
            "[ERROR] [%d] Не удалось установить соединение с БД в цикле воркера: %s",
            ERR_DB_CONNECTION,
            exc,
            exc_info=True,
        )
    except SQLAlchemyError as exc:
        summary["errors"] += 1
        logger.error(
            "[ERROR] [%d] Не удалось получить список активных источников из БД: %s",
            ERR_DB_FETCH,
            exc,
            exc_info=True,
        )
    except Exception as exc:
        summary["errors"] += 1
        logger.error(
            "[ERROR] [%d] Критическая ошибка в цикле опроса воркера: %s",
            ERR_DB_FETCH,
            exc,
            exc_info=True,
        )
    finally:
        if db is not None:
            try:
                db.close()
                logger.info("[INFO] Сессия БД цикла опроса RSS закрыта")
            except Exception as exc:
                logger.error(
                    "[ERROR] [%d] Ошибка при закрытии сессии БД: %s",
                    ERR_DB_CONNECTION,
                    exc,
                    exc_info=True,
                )

    logger.info(
        "[INFO] Цикл опроса RSS завершён: источников=%d, новых записей=%d, ошибок=%d",
        summary["sources"],
        summary["new_items"],
        summary["errors"],
    )
    return summary


def run_worker(
    stop_event: Optional[threading.Event] = None,
    max_cycles: Optional[int] = None,
) -> None:
    """Запускает бесконечный (или ограниченный max_cycles) цикл фонового воркера.

    Между циклами выдерживается пауза длиной settings.RSS_POLL_INTERVAL_SECONDS
    с поддержкой мгновенного пробуждения при получении сигнала остановки.

    Args:
        stop_event: событие остановки воркера (создаётся автоматически, если не передано).
        max_cycles: опциональное ограничение числа итераций (удобно для тестов).
    """
    event: threading.Event = stop_event if stop_event is not None else threading.Event()
    # Гарантируем положительный интервал опроса, чтобы избежать зацикливания без паузы
    poll_interval: int = max(int(settings.RSS_POLL_INTERVAL_SECONDS), 1)
    completed_cycles: int = 0

    logger.info(
        "[INFO] Фоновый RSS-воркер запущен (интервал опроса: %d сек)",
        poll_interval,
    )

    try:
        while not event.is_set():
            try:
                run_poll_cycle()
            except Exception as exc:
                # Внешняя защита, чтобы контейнер воркера не падал с перезапуском
                logger.error(
                    "[ERROR] [%d] Непредвиденный сбой итерации воркера: %s",
                    ERR_REMOTE_UNAVAILABLE,
                    exc,
                    exc_info=True,
                )

            completed_cycles += 1
            if max_cycles is not None and completed_cycles >= max_cycles:
                logger.info(
                    "[INFO] Достигнут предел циклов воркера (%d), завершение работы",
                    max_cycles,
                )
                break

            logger.info("[INFO] Ожидание %d сек до следующего цикла опроса RSS", poll_interval)
            # event.wait возвращает True, если поступил сигнал остановки во время ожидания
            event.wait(timeout=poll_interval)
    finally:
        logger.info("[INFO] Фоновый RSS-воркер остановлен (выполнено циклов: %d)", completed_cycles)


def _configure_logging() -> None:
    """Настраивает базовое форматирование логов при автономном запуске модуля."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> None:
    """Точка входа модуля при запуске командой `python -m app.worker`."""
    _configure_logging()
    stop_event: threading.Event = threading.Event()

    def _handle_shutdown_signal(signum: int, _frame: Optional[FrameType]) -> None:
        """Обработчик системных сигналов SIGINT/SIGTERM для корректной остановки воркера."""
        logger.info("[INFO] Получен сигнал завершения (%d), инициирована остановка воркера", signum)
        stop_event.set()

    # Подписываемся на сигналы остановки контейнера Docker (SIGTERM) и терминала (SIGINT)
    try:
        signal.signal(signal.SIGTERM, _handle_shutdown_signal)
        signal.signal(signal.SIGINT, _handle_shutdown_signal)
    except ValueError as exc:
        # В неглавном потоке регистрация сигналов недоступна (например, в многопоточных тестах)
        logger.error(
            "[ERROR] [%d] Не удалось зарегистрировать обработчики сигналов: %s",
            ERR_INVALID_DATA,
            exc,
        )

    run_worker(stop_event=stop_event)


if __name__ == "__main__":
    main()
