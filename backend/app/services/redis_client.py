"""Redis leases and cached polling state for the RSS worker."""

import json
import logging
from contextvars import ContextVar
from functools import lru_cache

from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import LockNotOwnedError, RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError
from redis.lock import Lock

from app.core.config import settings

logger: logging.Logger = logging.getLogger(__name__)
_owned_locks: ContextVar[dict[str, Lock] | None] = ContextVar("rss_owned_locks", default=None)


@lru_cache(maxsize=1)
def _client(url: str) -> Redis:
    """Build the connection pool on first use so Redis is optional at startup."""
    return Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)


def _log_failure(operation: str, error: Exception, source_id: int | None = None) -> None:
    """Classify connection and data errors without exposing the URL, lock token or cached state."""
    code: int = 1001 if isinstance(error, (RedisConnectionError, RedisTimeoutError)) else 1002
    logger.error(
        "[ERROR] RSS Redis operation=%s code=%d source_id=%s error=%s",
        operation, code, source_id, type(error).__name__,
    )


def acquire_lock(key: str, ttl: int) -> bool:
    """Acquire a lease without waiting. A failed acquisition grants no ownership."""
    if ttl <= 0:
        logger.error("[ERROR] Invalid RSS lock TTL code=1002 ttl=%d", ttl)
        return False
    try:
        lock: Lock = _client(settings.REDIS_URL).lock(
            f"rss:lock:{key}", timeout=ttl, thread_local=False,
        )
        if not lock.acquire(blocking=False):
            logger.info("[INFO] RSS lock already held")
            return False
        # Contexts can inherit this mapping. Replace it to keep later acquisitions local.
        _owned_locks.set({**(_owned_locks.get() or {}), key: lock})
        logger.info("[INFO] Acquired RSS lock ttl=%d", ttl)
        return True
    except (RedisError, ValueError) as error:
        _log_failure("acquire_lock", error)
        return False


def release_lock(key: str) -> None:
    """Release this caller's lease. Redis compares its token before deleting."""
    owned: dict[str, Lock] = _owned_locks.get() or {}
    lock: Lock | None = owned.get(key)
    if lock is None:
        return
    remaining: dict[str, Lock] = owned.copy()
    del remaining[key]
    _owned_locks.set(remaining)
    try:
        lock.release()
        logger.info("[INFO] Released RSS lock")
    except LockNotOwnedError:
        # The lease expired. A later owner's lease must survive.
        logger.info("[INFO] RSS lock ownership expired before release")
    except (RedisError, ValueError) as error:
        _log_failure("release_lock", error)


def get_poll_state(source_id: int) -> dict | None:
    """Read cached JSON state. Missing, expired or unavailable state returns None."""
    try:
        value: str | None = _client(settings.REDIS_URL).get(f"rss:poll:{source_id}")
        if value is None:
            logger.info("[INFO] No cached RSS poll state source_id=%d", source_id)
            return None
        state: object = json.loads(value)
        if not isinstance(state, dict):
            raise ValueError("Expected an object in the poll state cache")
        logger.info("[INFO] Read RSS poll state source_id=%d", source_id)
        return state
    except (RedisError, ValueError) as error:
        _log_failure("get_poll_state", error, source_id)
        return None


def set_poll_state(source_id: int, state: dict, ttl: int) -> None:
    """Store the polling state and its expiration in a single Redis command."""
    try:
        payload: str = json.dumps(state, ensure_ascii=False, allow_nan=False)
        # SET with EX writes the value and its expiry atomically.
        _client(settings.REDIS_URL).set(f"rss:poll:{source_id}", payload, ex=ttl)
        logger.info("[INFO] Stored RSS poll state source_id=%d ttl=%d", source_id, ttl)
    except (RedisError, ValueError, TypeError) as error:
        _log_failure("set_poll_state", error, source_id)
