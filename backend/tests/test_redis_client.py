"""Redis service checks; set RSS_TEST_REDIS_URL to exercise real locks and expirations."""

import logging
import socket
import time
from collections.abc import Iterator
from contextvars import Context, ContextVar
from os import getenv
from unittest.mock import Mock
from uuid import uuid4

import pytest
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.lock import Lock

from app.core.config import settings
from app.services import redis_client as cache


@pytest.fixture
def redis_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Redis]:
    """Use only the explicitly selected test server; each test uses its own short-lived keys."""
    url: str | None = getenv("RSS_TEST_REDIS_URL")
    if not url:
        pytest.skip("Set RSS_TEST_REDIS_URL to run Redis integration tests")
    monkeypatch.setattr(settings, "REDIS_URL", url)
    with Redis.from_url(url, decode_responses=True) as client:
        assert client.ping()
        yield client


def test_lease_contention_and_release(redis_server: Redis, caplog: pytest.LogCaptureFixture) -> None:
    """A contending caller cannot release the owner's lease and can acquire it after release."""
    caplog.set_level(logging.INFO, logger=cache.__name__)
    key: str = f"test-{uuid4().hex}"
    owner: Context = Context()
    peer: Context = Context()
    assert owner.run(cache.acquire_lock, key, 30)
    try:
        assert not peer.run(cache.acquire_lock, key, 30)
        peer.run(cache.release_lock, key)
        assert not peer.run(cache.acquire_lock, key, 30)
        assert 0 < redis_server.ttl(f"rss:lock:{key}") <= 30
    finally:
        owner.run(cache.release_lock, key)
    assert peer.run(cache.acquire_lock, key, 30)
    peer.run(cache.release_lock, key)
    assert "[INFO] Acquired RSS lock" in caplog.text
    assert "[INFO] Released RSS lock" in caplog.text
    assert key not in caplog.text


def test_expired_owner_cannot_release_a_new_lease(
    redis_server: Redis, caplog: pytest.LogCaptureFixture,
) -> None:
    """After Redis expires a lease, releasing its old token leaves the new token intact."""
    caplog.set_level(logging.INFO, logger=cache.__name__)
    key: str = f"test-{uuid4().hex}"
    first: Context = Context()
    second: Context = Context()
    assert first.run(cache.acquire_lock, key, 1)
    deadline: float = time.monotonic() + 5
    while redis_server.exists(f"rss:lock:{key}") and time.monotonic() < deadline:
        time.sleep(0.05)
    assert second.run(cache.acquire_lock, key, 30)
    try:
        first.run(cache.release_lock, key)
        assert not first.run(cache.acquire_lock, key, 30)
        assert "ownership expired" in caplog.text
    finally:
        second.run(cache.release_lock, key)


def test_state_roundtrip_and_expiry(redis_server: Redis, caplog: pytest.LogCaptureFixture) -> None:
    """Poll state is a per-source JSON object with a real Redis expiration."""
    caplog.set_level(logging.INFO, logger=cache.__name__)
    source_id: int = uuid4().int
    state: dict = {"message": "Лента проверена", "count": 4}
    assert cache.get_poll_state(source_id) is None
    cache.set_poll_state(source_id, state, 30)
    assert cache.get_poll_state(source_id) == state
    assert cache.get_poll_state(source_id + 1) is None
    assert 0 < redis_server.ttl(f"rss:poll:{source_id}") <= 30
    cache.set_poll_state(source_id, state, 1)
    deadline: float = time.monotonic() + 5
    while redis_server.exists(f"rss:poll:{source_id}") and time.monotonic() < deadline:
        time.sleep(0.05)
    assert cache.get_poll_state(source_id) is None
    assert "[INFO] Stored RSS poll state" in caplog.text
    assert "[INFO] Read RSS poll state" in caplog.text
    assert "Лента проверена" not in caplog.text


@pytest.mark.parametrize("payload", ["{private-invalid-json", '["private-value"]'])
def test_invalid_cached_state(
    redis_server: Redis, payload: str, caplog: pytest.LogCaptureFixture,
) -> None:
    """Malformed JSON and valid JSON of the wrong type give a miss and a coded error."""
    source_id: int = uuid4().int
    key: str = f"rss:poll:{source_id}"
    redis_server.set(key, payload, ex=30)
    try:
        assert cache.get_poll_state(source_id) is None
    finally:
        redis_server.delete(key)
    assert "operation=get_poll_state code=1002" in caplog.text
    assert "private" not in caplog.text


def test_redis_unavailable(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """A reserved TCP port without a listening server reliably produces a connection refusal."""
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        monkeypatch.setattr(settings, "REDIS_URL", f"redis://127.0.0.1:{port.getsockname()[1]}")
        assert cache.acquire_lock("private-key", 1) is False
        assert cache.get_poll_state(7) is None
        assert cache.set_poll_state(7, {"secret": "private-state"}, 1) is None
    for operation in ("acquire_lock", "get_poll_state", "set_poll_state"):
        assert any(
            record.levelno == logging.ERROR and f"operation={operation} code=1001" in record.getMessage()
            for record in caplog.records
        )
    assert "private" not in caplog.text


def test_connection_lost_during_release(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed release logs once and discards the local lease handle; Redis still enforces its TTL."""
    lock: Mock = Mock(spec=Lock)
    lock.release.side_effect = RedisConnectionError("private connection details")
    owned: ContextVar = ContextVar("test_locks", default={"key": lock})
    monkeypatch.setattr(cache, "_owned_locks", owned)
    assert cache.release_lock("key") is None
    assert cache.release_lock("key") is None
    lock.release.assert_called_once()
    assert "operation=release_lock code=1001" in caplog.text
    assert "private connection details" not in caplog.text


def test_invalid_ttl_and_state(caplog: pytest.LogCaptureFixture) -> None:
    """Invalid lock TTL and non-JSON poll state use the data error code."""
    assert not cache.acquire_lock("key", 0)
    cache.set_poll_state(7, {"value": object()}, 30)
    assert any(
        record.levelno == logging.ERROR and "TTL code=1002" in record.getMessage()
        for record in caplog.records
    )
    assert "operation=set_poll_state code=1002" in caplog.text
