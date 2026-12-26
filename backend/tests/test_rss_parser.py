"""RSS/Atom checks; set RSS_TEST_DATABASE_URL to include tests on migrated PostgreSQL."""

import logging
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from os import getenv
from pathlib import Path
from threading import Barrier, Thread
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import Engine, RowMapping, create_engine, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.services import rss_parser as parser
from app.services.rss_parser import FeedError, ParsedItem, fetch_and_parse, save_new_items, validate_feed

_RSS: str = """<rss version="2.0"><channel><title>Новости</title>
<item><title>Старт</title><link>story</link><description>Отчёт команды</description>
<pubDate>Fri, 04 Dec 2026 18:30:00 +0400</pubDate><guid isPermaLink="false">article-1</guid></item>
<item><title>Без GUID</title><link>https://example.org/second</link></item>
<item><title>Без идентификатора и ссылки</title></item></channel></rss>"""
_ATOM: str = """<feed xmlns="http://www.w3.org/2005/Atom"><title>Атом</title>
<entry><id>urn:article:1</id><title>Доклад</title><link rel="self" href="meta"/>
<link rel="alternate" href="story"/><summary>Описание</summary>
<published>2026-12-04T12:30:00Z</published><updated>2026-12-05T11:00:00Z</updated></entry>
<entry><id>urn:article:2</id><title>Протокол</title><content>Текст</content>
<updated>2026-12-05T11:00:00Z</updated></entry></feed>"""
_ATOM_ENTRY: str = """<a:entry xmlns:a="http://www.w3.org/2005/Atom">
<a:id>urn:report:42</a:id><a:title>Отчёт</a:title><a:updated>2026-12-05T11:00:00Z</a:updated>
<a:author><a:name>Команда</a:name></a:author><a:summary>Итоги</a:summary>
<a:link rel="self" href="entry.atom"/>
<a:link rel="alternate" type="application/pdf" href="report.pdf"/></a:entry>"""
_EMPTY_ATOM: str = """<a:feed xmlns:a="http://www.w3.org/2005/Atom">
<a:id>urn:feed:reports</a:id><a:title>Отчёты</a:title><a:updated>2026-12-05T11:00:00Z</a:updated>
<a:author><a:name>Команда</a:name></a:author></a:feed>"""


@pytest.fixture(autouse=True)
def permit_local_fixture(monkeypatch):
    original = parser._resolve_public_ips
    def resolve(host, port):
        if host == "127.0.0.1":
            return ["127.0.0.1"]
        return original(host, port)
    monkeypatch.setattr(parser, "_resolve_public_ips", resolve)


@pytest.fixture(scope="module")
def feed_origin(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Serve reproducible feed documents locally, including a valid feed labeled text/plain."""
    directory: Path = tmp_path_factory.mktemp("feeds")
    documents: dict[str, str] = {
        "feed.rss": _RSS,
        "feed.atom": _ATOM,
        "reports.atom": _EMPTY_ATOM.replace("</a:feed>", _ATOM_ENTRY + "</a:feed>"),
        "single.atom": _ATOM_ENTRY,
        "empty.atom": _EMPTY_ATOM,
        "readable.txt": _RSS,
        "empty.rss": '<rss version="2.0"><channel><title>Empty</title></channel></rss>',
        "broken.rss": '<rss version="2.0"><channel><item></rss>',
        "page.html": "<html><body>Website</body></html>",
    }
    for name, content in documents.items():
        (directory / name).write_text(content, encoding="utf-8")
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(directory))
    ) as server:
        thread: Thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def test_rss_fields_and_batch_log(feed_origin: str, caplog: pytest.LogCaptureFixture) -> None:
    """Keep identifiable entries, normalize dates to UTC and log the batch without its body."""
    caplog.set_level(logging.INFO, logger=parser.__name__)
    items: list[ParsedItem] = fetch_and_parse(feed_origin + "/feed.rss")
    assert items == [
        ParsedItem(
            "Старт", feed_origin + "/story", "Отчёт команды",
            datetime(2026, 12, 4, 14, 30, tzinfo=UTC), "article-1",
        ),
        ParsedItem("Без GUID", "https://example.org/second", "", None, None),
    ]
    assert "[INFO] Downloaded feed" in caplog.text
    assert "format=rss20 entries=3 accepted=2" in caplog.text
    assert "Отчёт команды" not in caplog.text


def test_atom_fields_and_date_fallback(feed_origin: str) -> None:
    """Use the alternate link, published date, and Atom's content and updated fallbacks."""
    first: ParsedItem
    second: ParsedItem
    first, second = fetch_and_parse(feed_origin + "/feed.atom")
    assert first == ParsedItem(
        "Доклад", feed_origin + "/story", "Описание",
        datetime(2026, 12, 4, 12, 30, tzinfo=UTC), "urn:article:1",
    )
    assert second.guid == "urn:article:2"
    assert second.link == ""
    assert second.description == "Текст"
    assert second.published_at == datetime(2026, 12, 5, 11, tzinfo=UTC)


def test_valid_empty_and_mislabeled_feeds(feed_origin: str, caplog: pytest.LogCaptureFixture) -> None:
    """Validation accepts empty feeds and recoverable content-type warnings."""
    caplog.set_level(logging.INFO, logger=parser.__name__)
    assert validate_feed(feed_origin + "/empty.rss") is None
    assert "[INFO] Feed validation succeeded" in caplog.text
    assert len(fetch_and_parse(feed_origin + "/readable.txt")) == 2


def test_atom_feed_root_required(feed_origin: str) -> None:
    """Both public operations reject a standalone Atom entry and allow an empty feed."""
    with pytest.raises(FeedError):
        validate_feed(feed_origin + "/single.atom")
    with pytest.raises(FeedError):
        fetch_and_parse(feed_origin + "/single.atom")
    assert validate_feed(feed_origin + "/empty.atom") is None
    assert fetch_and_parse(feed_origin + "/empty.atom") == []


@pytest.mark.parametrize(("links", "expected_path"), [
    ('<link rel="self" href="entry.atom"/><link rel="enclosure" href="audio.mp3"/>', ""),
    ('<link type="text/plain" href="report.txt"/>', "/report.txt"),
    ('<link type="application/pdf" href="report.pdf"/><link type="text/html" href="article"/>', "/article"),
])
def test_atom_link_selection(links: str, expected_path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Default rel is alternate; preserve the HTML preference and ignore non-article relations."""
    url: str = "https://example.org/feed.atom"
    document: str = _EMPTY_ATOM.replace(
        "</a:feed>",
        '<entry xmlns="http://www.w3.org/2005/Atom"><id>urn:test:1</id>'
        f'<title>Article</title><updated>2026-12-05T11:00:00Z</updated><content>Text</content>{links}'
        '</entry></a:feed>',
    )
    response: httpx.Response = httpx.Response(
        200, content=document.encode(), request=httpx.Request("GET", url),
        headers={"Content-Type": "application/atom+xml"},
    )
    monkeypatch.setattr(parser, "_download_feed", Mock(return_value=response))
    item: ParsedItem = fetch_and_parse(url)[0]
    assert item.guid == "urn:test:1"
    assert item.link == ("https://example.org" + expected_path if expected_path else "")


def test_legacy_atom_feed_root(monkeypatch: pytest.MonkeyPatch) -> None:
    """The root check still accepts the Atom 0.3 namespace and its declared XML encoding."""
    url: str = "https://example.org/feed.atom"
    document: str = """<?xml version="1.0" encoding="utf-16"?>
<feed xmlns="http://purl.org/atom/ns#" version="0.3"><title>Отчёты</title></feed>"""
    response: httpx.Response = httpx.Response(
        200, content=document.encode("utf-16"), request=httpx.Request("GET", url),
        headers={"Content-Type": "application/atom+xml"},
    )
    monkeypatch.setattr(parser, "_download_feed", Mock(return_value=response))
    assert validate_feed(url) is None


def test_pdf_alternate_is_stored_separately_from_atom_id(source_database: Engine, feed_origin: str) -> None:
    """A non-HTML alternate supplies the stored URL; the Atom ID still identifies repeated polls."""
    items: list[ParsedItem] = fetch_and_parse(feed_origin + "/reports.atom")
    assert len(items) == 1
    expected_url: str = feed_origin + "/report.pdf"
    assert (items[0].guid, items[0].link) == ("urn:report:42", expected_url)
    with Session(source_database) as db:
        assert save_new_items(db, 1, items) == 1
        assert save_new_items(db, 1, fetch_and_parse(feed_origin + "/reports.atom")) == 0
        assert db.execute(text("SELECT external_id, link FROM news_items")).one() == (
            "urn:report:42", expected_url,
        )


@pytest.mark.parametrize(("path", "code"), [("/broken.rss", 1002), ("/page.html", 1002), ("/absent", 1001)])
def test_bad_source_does_not_affect_next_feed(
    feed_origin: str, path: str, code: int, caplog: pytest.LogCaptureFixture,
) -> None:
    """One bad source gives a coded error, then the next source parses successfully."""
    with pytest.raises(FeedError):
        validate_feed(feed_origin + path)
    assert any(
        record.levelno == logging.ERROR and f"code={code}" in record.getMessage()
        for record in caplog.records
    )
    assert fetch_and_parse(feed_origin + "/feed.atom")


def test_timeout_is_forwarded_and_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """Pass the caller's timeout and convert transport errors without logging the URL."""
    url: str = "https://example.org/feed?private=secret"
    get: Mock = Mock(side_effect=httpx.ReadTimeout("secret"))
    monkeypatch.setattr(parser, "_download_feed", get)
    with pytest.raises(FeedError):
        fetch_and_parse(url, timeout=2)
    get.assert_called_once_with(url, 2)
    assert "[ERROR] Feed download failed code=1001" in caplog.text
    assert "secret" not in caplog.text


def test_invalid_url_and_parser_exception(
    feed_origin: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """Map invalid inputs and unexpected parser exceptions to a single-source error."""
    with pytest.raises(FeedError):
        fetch_and_parse("invalid")
    assert "code=1002" in caplog.text
    caplog.clear()
    monkeypatch.setattr(parser.feedparser, "parse", Mock(side_effect=ValueError("private XML")))
    with pytest.raises(FeedError):
        fetch_and_parse(feed_origin + "/feed.rss")
    assert "[ERROR] Feed parsing failed code=1002" in caplog.text
    assert "private XML" not in caplog.text


@pytest.fixture
def source_database() -> Iterator[Engine]:
    """Apply the project migration in a private schema and remove only that schema afterwards."""
    url: str | None = getenv("RSS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set RSS_TEST_DATABASE_URL to run RSS storage tests on PostgreSQL")
    schema: str = f"rss_parser_{uuid4().hex}"
    engine: Engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    migration: Path = Path(__file__).resolve().parents[1] / "migrations" / "120120261010_init.sql"
    try:
        with engine.begin() as db:
            db.execute(CreateSchema(schema))
            for migration in sorted(migration.parent.glob("*.sql")):
                db.exec_driver_sql(migration.read_text(encoding="utf-8-sig"))
            db.exec_driver_sql("INSERT INTO users(email, password_hash) VALUES ('test@example.org', 'test')")
            db.exec_driver_sql(
                "INSERT INTO sources(user_id, url) VALUES (1, 'https://one'), (1, 'https://two')"
            )
        yield engine
    finally:
        try:
            with engine.begin() as db:
                db.execute(DropSchema(schema, cascade=True, if_exists=True))
        finally:
            engine.dispose()


def test_pg_deduplication_and_counts(
    source_database: Engine, feed_origin: str, caplog: pytest.LogCaptureFixture,
) -> None:
    """Check the saved columns, repeats, changed GUID/link and isolation between sources."""
    caplog.set_level(logging.INFO, logger=parser.__name__)
    items: list[ParsedItem] = fetch_and_parse(feed_origin + "/feed.rss")
    with Session(source_database) as db:
        assert save_new_items(db, 1, []) == 0
        assert save_new_items(db, 1, items + items) == 2
        assert "source_id=1 received=4 inserted=2" in caplog.text
        assert save_new_items(db, 1, items) == 0
        assert save_new_items(db, 1, [replace(items[0], guid="some-other-guid")]) == 0
        assert save_new_items(db, 1, [replace(items[0], link="https://other.example")]) == 0
        assert save_new_items(db, 2, items) == 2
        saved: Sequence[RowMapping] = db.execute(text("""
            SELECT title, link, summary, published_at, external_id
            FROM news_items WHERE source_id=1 ORDER BY id
        """)).mappings().all()
    assert dict(saved[0]) == {
        "title": "Старт",
        "link": items[0].link,
        "summary": items[0].description,
        "published_at": items[0].published_at,
        "external_id": items[0].guid,
    }
    assert saved[1]["external_id"] == items[1].link
    assert saved[1]["published_at"] is not None


def test_pg_long_id_and_read_rollback(source_database: Engine, caplog: pytest.LogCaptureFixture) -> None:
    """A failed lookup leaves the session usable, and distinct long IDs fit the SQL schema."""
    items: list[ParsedItem] = [ParsedItem("T" * 530, "", "", None, "x" * 512 + suffix) for suffix in "ab"]
    with Session(source_database) as db:
        with pytest.raises(FeedError):
            save_new_items(db, 9999, items)
        assert "code=2003 source_id=9999" in caplog.text
        assert save_new_items(db, 1, items) == 2
        assert save_new_items(db, 1, items) == 0
        assert db.scalar(text("SELECT max(length(title)) FROM news_items")) == 512


def test_pg_concurrent_polls(source_database: Engine) -> None:
    """Two simultaneous polls reporting different GUIDs for the same URL insert one row."""
    ready: Barrier = Barrier(2)

    def poll(guid: str) -> int:
        """Poll in a separate session and transaction."""
        with Session(source_database) as db:
            ready.wait(timeout=5)
            return save_new_items(db, 1, [ParsedItem("Article", "https://example.org/story", "", None, guid)])

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(poll, ["first", "second"])) == [0, 1]


def test_db_connection_and_commit_errors(caplog: pytest.LogCaptureFixture) -> None:
    """Connection and commit failures carry distinct codes and never announce a saved batch."""
    caplog.set_level(logging.INFO, logger=parser.__name__)
    item: ParsedItem = ParsedItem("Private title", "https://example.org", "", None, "id")
    db: Mock = Mock(spec=Session)
    db.connection.side_effect = OperationalError(None, None, OSError("private connection details"))
    with pytest.raises(FeedError):
        save_new_items(db, 1, [item])
    assert "code=2001" in caplog.text
    db.rollback.assert_called_once()

    caplog.clear()
    db.connection.side_effect = None
    db.execute.return_value.scalar_one.return_value = "https://example.org/rss"
    db.execute.return_value.scalars.return_value.all.return_value = []
    db.execute.return_value.mappings.return_value.all.return_value = []
    db.execute.return_value.all.return_value = [(1,)]
    db.commit.side_effect = SQLAlchemyError("private connection details")
    with pytest.raises(FeedError):
        save_new_items(db, 1, [item])
    assert "code=2002" in caplog.text
    assert "[INFO] Saved" not in caplog.text
    assert "private connection details" not in caplog.text
    assert "Private title" not in caplog.text
    assert db.rollback.call_count == 2


def test_disconnect_during_read_and_rollback(caplog: pytest.LogCaptureFixture) -> None:
    """Preserve the disconnect as the primary cause even if the cleanup query also fails."""
    db: Mock = Mock(spec=Session)
    disconnect: OperationalError = OperationalError(
        None, None, OSError("private details"), connection_invalidated=True,
    )
    db.execute.side_effect = disconnect
    db.rollback.side_effect = SQLAlchemyError("private rollback details")
    item: ParsedItem = ParsedItem("Item", "", "", None, "id")
    with pytest.raises(FeedError) as caught:
        save_new_items(db, 1, [item])
    assert caught.value.__cause__ is disconnect
    assert "[ERROR] Feed storage failed code=2001" in caplog.text
    assert "[ERROR] Feed rollback failed code=2002" in caplog.text
    assert "private" not in caplog.text


def test_permanent_group_and_reimport_race(source_database: Engine) -> None:
    """Real PostgreSQL transactions: importer/delete share a feed lock across subscriptions."""
    from app.services.news_service import moderate, permanent_delete
    from app.models.news import DeletedRSS, NewsItem
    from sqlalchemy import select
    first=ParsedItem("Title","https://example.org/article","content",None,"first-guid")
    second=replace(first,guid="changed-guid")
    with Session(source_database) as db:
        db.execute(text("INSERT INTO users(email,password_hash) VALUES ('second@example.org','x')"))
        db.execute(text("INSERT INTO sources(user_id,url) VALUES (2,'https://one')"))
        db.commit()
        assert save_new_items(db,1,[first])==1
        assert save_new_items(db,3,[second])==1
        one_id=db.scalar(select(NewsItem.id).where(NewsItem.source_id==1))
        moderate(db,"rss",one_id,True)
    ready=Barrier(2)
    def importer():
        with Session(source_database) as db:
            ready.wait(timeout=5)
            return save_new_items(db,3,[second])
    def deleter():
        with Session(source_database) as db:
            ready.wait(timeout=5)
            permanent_delete(db,"rss",one_id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        f=pool.submit(importer); g=pool.submit(deleter); f.result(); g.result()
    with Session(source_database) as db:
        assert db.scalar(text("SELECT count(*) FROM news_items"))==0
        assert db.scalar(text("SELECT count(*) FROM deleted_rss"))>=3
        # Re-poll, changed GUID with the same link, and another genuinely distinct story.
        assert save_new_items(db,1,[first,replace(first,guid="again")])==0
        assert save_new_items(db,3,[second])==0
        assert save_new_items(db,1,[ParsedItem("Different","https://example.org/other","",None,"different")])==1

def test_pg_upgrade_preserves_legacy_records_and_closes_global_hide_aliases():
    """Migrate the actual old dev schema; never turn a reader hide into a global hide."""
    url = getenv("RSS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set RSS_TEST_DATABASE_URL to run the legacy PostgreSQL migration check")
    schema = f"rss_upgrade_{uuid4().hex}"
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    directory = Path(__file__).resolve().parents[1] / "migrations"
    files = sorted(directory.glob("*.sql"))
    def projection(db, query):
        return [tuple(row) for row in db.execute(text(query))]
    old_queries = {
        "users": "SELECT id,email,password_hash,role,created_at FROM users ORDER BY id",
        "sources": "SELECT id,user_id,url,title,last_parsed_at,created_at FROM sources ORDER BY id",
        "news": "SELECT id,source_id,external_id,title,summary,link,published_at,created_at FROM news_items ORDER BY id",
        "posts": "SELECT id,user_id,title,content_html,created_at,updated_at FROM posts ORDER BY id",
        "hides": "SELECT id,user_id,source_id,external_id,hidden_at FROM hidden_news ORDER BY id",
    }
    try:
        with engine.begin() as db:
            db.execute(CreateSchema(schema))
            db.exec_driver_sql(files[0].read_text(encoding="utf-8-sig"))
            db.exec_driver_sql("""
                INSERT INTO users(email,password_hash,role) VALUES
                ('admin@upgrade.invalid','synthetic','admin'),
                ('alice@upgrade.invalid','synthetic','user'),
                ('bob@upgrade.invalid','synthetic','user');
                INSERT INTO sources(user_id,url,title,status,last_parsed_at) VALUES
                (1,'https://shared.invalid/rss','A','active','2026-01-01T01:00:00Z'),
                (2,'https://shared.invalid/rss','B','active','2026-01-01T02:00:00Z'),
                (3,'https://shared.invalid/rss','C','active','2026-01-01T03:00:00Z'),
                (3,'https://other.invalid/rss','Other','disabled','2026-01-01T04:00:00Z'),
                (2,'https://error.invalid/rss','Retry','error','2026-01-01T05:00:00Z');
                INSERT INTO news_items(source_id,external_id,title,summary,link,published_at) VALUES
                (1,'g1','A','a','https://linked.invalid/l1','2026-01-01T00:00:00Z'),
                (2,'g1','B','b','https://linked.invalid/l2','2026-01-01T00:00:00Z'),
                (3,'g2','C','c','https://linked.invalid/l2','2026-01-01T00:00:00Z'),
                (4,'g2','Other','d','https://linked.invalid/l2','2026-01-01T00:00:00Z'),
                (2,'private','Only Alice','e','https://linked.invalid/private','2026-01-01T00:00:00Z'),
                (3,'private','Bob copy','f','https://linked.invalid/private','2026-01-01T00:00:00Z'),
                (5,'retry','Retry item','g','https://error.invalid/story','2026-01-01T00:00:00Z'),
                (1,'restored','Previously restored','h','https://linked.invalid/restored','2026-01-01T00:00:00Z');
                INSERT INTO hidden_news(user_id,source_id,external_id,hidden_at) VALUES
                (1,1,'g1','2026-01-02T01:00:00Z'),
                (1,1,'no-longer-present','2026-01-03T02:00:00Z'),
                (2,2,'private','2026-01-04T03:00:00Z'),
                (1,1,'restored','2026-01-04T04:00:00Z');
                INSERT INTO posts(user_id,title,content_html) VALUES
                (1,'Admin to publish','<p>Published after migration one</p>'),
                (1,'Admin old private','<p>Keep private</p>'),
                (2,'Reader old private','<p>Keep user data</p>');
            """)
            before = {table: projection(db, sql) for table, sql in old_queries.items()}
            db.exec_driver_sql(files[1].read_text(encoding="utf-8-sig"))
            assert db.scalar(text("SELECT COUNT(*) FROM posts WHERE published_at IS NOT NULL")) == 0
            # The intermediate deployed schema already supports publications.
            db.exec_driver_sql("UPDATE posts SET published_at='2026-01-05T01:00:00Z' WHERE id=1")
            db.exec_driver_sql(files[2].read_text(encoding="utf-8-sig"))
            # A site may have already applied migrations one and two and then
            # restored a group. Keep its old personal audit row but remove the
            # current global marker exactly as the moderator restore did.
            assert db.scalar(text("SELECT COUNT(*) FROM global_hidden_rss WHERE external_id='restored'")) == 1
            db.exec_driver_sql("DELETE FROM global_hidden_rss WHERE external_id='restored'")
            for migration in files[3:]:
                db.exec_driver_sql(migration.read_text(encoding="utf-8-sig"))
            assert before == {table: projection(db, sql) for table, sql in old_queries.items()}
            assert projection(db, "SELECT id,status,last_poll_failed FROM sources ORDER BY id") == [
                (1,"active",False),(2,"active",False),(3,"active",False),(4,"disabled",False),(5,"active",True)]
            assert projection(db, "SELECT id,published_at IS NOT NULL FROM posts ORDER BY id") == [
                (1,True),(2,False),(3,False)]
            # These three rows form one transitive GUID/link group within one RSS URL.
            # The same link/GUID in another feed and Alice's old personal hide
            # must never be made globally hidden by the upgrade.
            blocked = projection(db, """
                SELECT i.id, MIN(g.hidden_at) FROM news_items i
                JOIN sources s ON s.id=i.source_id
                JOIN global_hidden_rss g ON g.feed_url=s.url
                AND (g.external_id=i.external_id OR (g.link<>'' AND g.link=i.link))
                GROUP BY i.id ORDER BY i.id
            """)
            assert [row[0] for row in blocked] == [1,2,3]
            assert all(row[1] == datetime(2026,1,2,1,tzinfo=UTC) for row in blocked)
            assert db.scalar(text("SELECT COUNT(*) FROM global_hidden_rss WHERE external_id='no-longer-present'")) == 1
            assert db.scalar(text("SELECT COUNT(*) FROM deleted_rss")) == 0
            assert db.scalar(text("SELECT COUNT(*) FROM global_hidden_rss WHERE external_id='private'")) == 0
            assert db.scalar(text("SELECT COUNT(*) FROM global_hidden_rss WHERE external_id='restored'")) == 0
            hidden_before = projection(db, "SELECT * FROM global_hidden_rss ORDER BY key")
            # Re-running the final corrective migration is safe, including on a
            # locally deployed installation whose first two migrations are applied.
            db.exec_driver_sql(files[-1].read_text(encoding="utf-8-sig"))
            assert projection(db, "SELECT * FROM global_hidden_rss ORDER BY key") == hidden_before
    finally:
        try:
            with engine.begin() as db:
                db.execute(DropSchema(schema, cascade=True, if_exists=True))
        finally:
            engine.dispose()
