"""Download RSS/Atom feeds and store newly discovered items in PostgreSQL."""

import hashlib
import http.client
import ipaddress
import socket
import ssl
import time
from app.services.rss_identity import entry_keys, lock_feed
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO, TextIOWrapper
from time import struct_time
from urllib.parse import urljoin
from xml.etree.ElementTree import iterparse

import feedparser
import httpx
from feedparser.exceptions import CharacterEncodingOverride, NonXMLContentType
from sqlalchemy import RowMapping, column, table, text
from sqlalchemy.dialects.postgresql import Insert, insert
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.sql.selectable import TableClause

logger: logging.Logger = logging.getLogger(__name__)


class FeedError(Exception):
    """One source could not be downloaded, parsed or saved."""


@dataclass(frozen=True)
class ParsedItem:
    """Fields shared by RSS and Atom entries before they are stored."""

    title: str
    link: str
    description: str
    published_at: datetime | None
    guid: str | None


def validate_feed(url: str) -> None:
    """Accept a readable RSS or Atom feed, including one without entries."""
    fetch_and_parse(url)
    logger.info("[INFO] Feed validation succeeded")


def _check_atom_root(content: bytes, feed: feedparser.FeedParserDict) -> None:
    """Require an Atom feed root, including for feeds without entries."""
    # feedparser reports the same version for a standalone entry. Read just the root
    # start tag using the encoding feedparser detected, including HTTP charset overrides.
    with TextIOWrapper(BytesIO(content), encoding=feed.encoding) as document:
        root_tag: str = next(iterparse(document, events=("start",)))[1].tag
    if feed.version == "atom10":
        valid: bool = root_tag == "{http://www.w3.org/2005/Atom}feed"
    else:
        # Older Atom feeds may use the draft namespace or an unqualified feed tag.
        valid = root_tag in {"{http://purl.org/atom/ns#}feed", "feed"}
    if not valid:
        raise FeedError("Expected an Atom feed document")


def _parse_entry(entry: feedparser.FeedParserDict, base_url: str, *, is_atom: bool) -> ParsedItem | None:
    """Normalize one entry, skipping items that cannot be identified on a later poll."""
    guid: str | None = entry.get("id", "").strip() or None
    link: str = entry.get("link", "").strip()
    if is_atom:
        # feedparser may copy atom:id to link. Only an actual alternate identifies
        # the published resource. Keep the preferred HTML link when it is present.
        alternate_links: list[str] = [
            ref["href"].strip() for ref in entry.get("links", [])
            if ref.get("rel", "alternate") == "alternate" and ref.get("href", "").strip()
        ]
        if link not in alternate_links:
            link = alternate_links[0] if alternate_links else ""
    if not (guid or link):
        return None

    # feedparser normalizes both timestamps to UTC. Some Atom feeds supply only updated.
    date: struct_time | None = entry.get("published_parsed") or entry.get("updated_parsed")
    return ParsedItem(
        title=entry.get("title", "").strip(),
        link=urljoin(base_url, link) if link else "",
        description=entry.get("summary", ""),
        published_at=datetime(*date[:6], tzinfo=UTC) if date else None,
        guid=guid,
    )


MAX_FEED_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 4


def _resolve_public_ips(host: str, port: int) -> list[str]:
    """Resolve once, reject mixed private/public DNS answers, return numerical peers."""
    results = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = list(dict.fromkeys(info[4][0] for info in results))
    if not addresses:
        raise ValueError("No feed host")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback
                or ip.is_link_local or (isinstance(ip, ipaddress.IPv6Address)
                    and (ip.ipv4_mapped is not None or ip.sixtofour is not None
                         or ip.teredo is not None or ip.scope_id is not None
                         or ip in ipaddress.IPv6Network("64:ff9b::/96")
                         or ip in ipaddress.IPv6Network("64:ff9b:1::/48")))):
            raise ValueError("Feed host must use a public IP address")
    return addresses


def _download_feed(url: str, timeout: int) -> httpx.Response:
    """Pinned TCP peers, original Host/TLS name, per-hop validation, no proxy or DNS rebinding."""
    target = httpx.URL(url)
    deadline = time.monotonic() + timeout
    for hop in range(MAX_REDIRECTS + 1):
        if target.scheme not in {"http", "https"} or not target.host or target.username or target.password:
            raise ValueError("Expected HTTP(S) without embedded credentials")
        host = target.raw_host.decode("ascii")
        port = target.port or (443 if target.scheme == "https" else 80)
        peers = _resolve_public_ips(host, port)
        # No system proxy; connect directly to one of the exact addresses already checked.
        conn = http.client.HTTPConnection(host, port)
        peer = None
        response = None
        try:
            for address in peers:
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Feed timeout")
                ipv6 = ":" in address
                candidate = socket.socket(socket.AF_INET6 if ipv6 else socket.AF_INET, socket.SOCK_STREAM)
                try:
                    candidate.settimeout(remaining)
                    candidate.connect((address, port, 0, 0) if ipv6 else (address,port))
                    if target.scheme == "https":
                        candidate = ssl.create_default_context().wrap_socket(candidate, server_hostname=host)
                    peer = candidate
                    break
                except (OSError, ssl.SSLError):
                    candidate.close()
            if peer is None:
                raise OSError("Cannot connect to feed host")
            conn.sock = peer
            conn.request("GET", target.raw_path.decode("ascii"), headers={
                "Host": target.netloc.decode("ascii"), "User-Agent": "UniversityRSS/1.0",
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.1",
                "Accept-Encoding": "identity", "Connection":"close",
            })
            # getresponse() closes conn.sock on HTTP/1.0 / Connection: close.
            # We own this one pinned socket and the response until the bounded read completes.
            response = http.client.HTTPResponse(peer)
            response.begin()
            if response.status in (301,302,303,307,308):
                location = response.getheader("Location")
                if not location or hop == MAX_REDIRECTS:
                    raise ValueError("Too many or invalid feed redirects")
                target = target.join(location)
                continue
            if response.getheader("Content-Encoding","identity").lower() not in ("identity",""):
                raise ValueError("Unsupported feed encoding")
            declared = response.getheader("Content-Length")
            if declared and int(declared)>MAX_FEED_BYTES:
                raise ValueError("Feed is too large")
            chunks = bytearray()
            while len(chunks)<=MAX_FEED_BYTES:
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Feed timeout")
                peer.settimeout(remaining)
                chunk=response.read1(min(65536,MAX_FEED_BYTES+1-len(chunks)))
                if not chunk:
                    break
                chunks.extend(chunk)
            if len(chunks)>MAX_FEED_BYTES:
                raise ValueError("Feed is too large")
            return httpx.Response(response.status, headers=dict(response.getheaders()), content=bytes(chunks),
                                  request=httpx.Request("GET",target))
        finally:
            if response is not None:
                response.close()
            conn.close()
            if peer is not None:
                peer.close()
    raise ValueError("Too many redirects")


def fetch_and_parse(url: str, timeout: int = 10) -> list[ParsedItem]:
    """Fetch over HTTP(S). Resolve article links against the final response URL."""
    try:
        response: httpx.Response = _download_feed(url, timeout)
        response.raise_for_status()
        logger.info("[INFO] Downloaded feed host=%s bytes=%d", response.url.host, len(response.content))
    except (httpx.InvalidURL, httpx.UnsupportedProtocol, httpx.DecodingError, ValueError) as error:
        logger.error("[ERROR] Invalid feed request or response code=1002 error=%s", type(error).__name__)
        raise FeedError("Could not download the feed") from error
    except (httpx.HTTPError, OSError, http.client.HTTPException) as error:
        logger.error("[ERROR] Feed download failed code=1001 error=%s", type(error).__name__)
        raise FeedError("Could not download the feed") from error

    try:
        # Pass a stream so feedparser never interprets the body as a URL or filename.
        feed: feedparser.FeedParserDict = feedparser.parse(
            BytesIO(response.content),
            response_headers={"content-type": response.headers.get("content-type", "application/xml")},
        )
        if not feed.version.startswith(("rss", "atom")):
            raise FeedError("Expected an RSS or Atom document")
        # Publishers can mislabel the MIME type or encoding of an otherwise readable feed.
        if feed.bozo and not isinstance(
            feed.bozo_exception, (CharacterEncodingOverride, NonXMLContentType)
        ):
            raise FeedError("Malformed feed") from feed.bozo_exception

        is_atom: bool = feed.version.startswith("atom")
        if is_atom:
            _check_atom_root(response.content, feed)
        items: list[ParsedItem] = []
        base_url: str = str(response.url)
        entry: feedparser.FeedParserDict
        for entry in feed.entries:
            item: ParsedItem | None = _parse_entry(entry, base_url, is_atom=is_atom)
            if item is not None:
                items.append(item)
    except FeedError as error:
        logger.error("[ERROR] Invalid feed code=1002 reason=%s", error)
        raise
    except Exception as error:
        # Third-party parsers may raise different exceptions for invalid input.
        logger.error("[ERROR] Feed parsing failed code=1002 error=%s", type(error).__name__)
        raise FeedError("Could not parse the feed") from error
    logger.info(
        "[INFO] Parsed feed format=%s entries=%d accepted=%d",
        feed.version, len(feed.entries), len(items),
    )
    return items


# Columns written by this service in migration 120120261010_init.sql.
_NEWS: TableClause = table(
    "news_items", column("id"), column("source_id"), column("external_id"),
    column("title"), column("summary"), column("link"), column("published_at"),
)


def _external_id(item: ParsedItem) -> str:
    """Use the publisher's GUID or fall back to the article URL."""
    identity: str = (item.guid or "").strip() or item.link.strip()
    # external_id is VARCHAR(512). Hashing keeps distinct IDs with a long shared prefix.
    if len(identity) > 512:
        return "sha256:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return identity


def save_new_items(db: Session, source_id: int, items: list[ParsedItem]) -> int:
    """Commit new items for one source and return the number actually inserted."""
    candidates: list[tuple[str, str, ParsedItem]] = [
        (_external_id(item), item.link.strip(), item) for item in items
    ]
    if not candidates:
        logger.info("[INFO] No feed items to save source_id=%d", source_id)
        return 0

    # Identify the failed stage without logging SQL parameters or the contents of a feed.
    error_code: int = 2001
    try:
        db.connection()
        error_code = 2003
        url = db.execute(text("SELECT url FROM sources WHERE id = :source_id"), {"source_id": source_id}).scalar_one()
        lock_feed(db, url)
        # The migration makes only (source_id, external_id) unique. Serialize
        # polls of this source so a changed GUID cannot race a matching link.
        db.execute(
            text("SELECT id FROM sources WHERE id = :source_id FOR NO KEY UPDATE"),
            {"source_id": source_id},
        ).scalar_one()
        # The same feed lock also protects moderation's irreversible transaction.
        tombstones = {key for identity, link, _ in candidates for key in entry_keys(url, identity, link)}
        blocked = set(db.execute(text("SELECT key FROM deleted_rss WHERE key = ANY(:keys)"),
                                 {"keys": list(tombstones)}).scalars().all())
        existing: Sequence[RowMapping] = db.execute(
            text("""
                SELECT external_id, link FROM news_items WHERE source_id = :source_id
                AND (external_id = ANY(:ids) OR link = ANY(:links))
            """),
            {
                "source_id": source_id,
                "ids": [identity for identity, _, _ in candidates if identity],
                "links": [link for _, link, _ in candidates if link],
            },
        ).mappings().all()
        logger.info("[INFO] Read matching feed items source_id=%d count=%d", source_id, len(existing))
        ids: set[str] = {row["external_id"] for row in existing}
        links: set[str] = {row["link"] for row in existing if row["link"]}
        rows: list[dict[str, object]] = []
        polled_at: datetime = datetime.now(UTC)
        for identity, link, item in candidates:
            if not identity or identity in ids or (link and link in links) or entry_keys(url, identity, link) & blocked:
                continue
            rows.append({
                "source_id": source_id,
                "external_id": identity,
                "title": item.title[:512],
                "summary": item.description,
                "link": link,
                "published_at": item.published_at or polled_at,
            })
            ids.add(identity)
            if link:
                links.add(link)

        error_code = 2002
        count: int = 0
        if rows:
            # RETURNING counts rows the database actually inserted after conflict handling.
            statement: Insert = insert(_NEWS).on_conflict_do_nothing(
                index_elements=["source_id", "external_id"],
            ).returning(_NEWS.c.id)
            count = len(db.execute(statement, rows).all())
        db.commit()
    except SQLAlchemyError as error:
        if isinstance(error, DBAPIError) and error.connection_invalidated:
            error_code = 2001
        logger.error(
            "[ERROR] Feed storage failed code=%d source_id=%d error=%s",
            error_code, source_id, type(error).__name__,
        )
        try:
            db.rollback()
        except SQLAlchemyError as rollback_error:
            logger.error(
                "[ERROR] Feed rollback failed code=2002 source_id=%d error=%s",
                source_id, type(rollback_error).__name__,
            )
        raise FeedError(f"Could not save feed items for source {source_id}") from error
    logger.info("[INFO] Saved feed items source_id=%d received=%d inserted=%d", source_id, len(items), count)
    return count
