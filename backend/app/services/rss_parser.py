"""Download RSS/Atom feeds and store newly discovered items in PostgreSQL."""

import hashlib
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


def fetch_and_parse(url: str, timeout: int = 10) -> list[ParsedItem]:
    """Fetch over HTTP(S). Resolve article links against the final response URL."""
    try:
        response: httpx.Response = httpx.get(url, timeout=timeout, follow_redirects=True)
        response.raise_for_status()
        logger.info("[INFO] Downloaded feed host=%s bytes=%d", response.url.host, len(response.content))
    except (httpx.InvalidURL, httpx.UnsupportedProtocol, httpx.DecodingError, ValueError) as error:
        logger.error("[ERROR] Invalid feed request or response code=1002 error=%s", type(error).__name__)
        raise FeedError("Could not download the feed") from error
    except httpx.HTTPError as error:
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
        # The migration makes only (source_id, external_id) unique. Serialize
        # polls of this source so a changed GUID cannot race a matching link.
        db.execute(
            text("SELECT id FROM sources WHERE id = :source_id FOR NO KEY UPDATE"),
            {"source_id": source_id},
        ).scalar_one()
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
            if not identity or identity in ids or (link and link in links):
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
