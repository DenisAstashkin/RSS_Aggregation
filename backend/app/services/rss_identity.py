"""Stable per-feed identity and transaction lock shared by importer and moderation."""
from hashlib import sha256
from sqlalchemy import text


def feed_entry_key(url: str, guid: str) -> str:
    # Preserve the key used by the original global_hidden_rss migration.
    return sha256(f"{len(url)}:{url}{guid}".encode("utf-8")).hexdigest()


def entry_keys(url: str, guid: str, link: str = "") -> set[str]:
    keys = {feed_entry_key(url, guid)}
    if link:
        keys.add(sha256(f"link:{len(url)}:{url}{link}".encode("utf-8")).hexdigest())
    return keys


def lock_feed(db, url: str) -> None:
    """Serialize import and permanent-delete for this feed including separate subscriptions.

    PostgreSQL releases the lock on commit or rollback; the in-memory SQLite test
    fixture exercises visibility, not concurrent transaction semantics.
    """
    if db.get_bind().dialect.name == "postgresql":
        lock_id = int.from_bytes(sha256(("rss-feed:" + url).encode("utf-8")).digest()[:8], "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_id})
