"""The same visibility query powers the feed, its counts and direct reader links."""
from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser

from fastapi import HTTPException
from sqlalchemy import Integer, Text, and_, case, cast, delete, exists, false, func, literal, or_, select, true, union_all
from sqlalchemy.orm import Session

from app.models import NewsItem, Post, Source, User
from app.models.news import GlobalHiddenRSS, DeletedRSS, HiddenNews
from app.services.rss_identity import entry_keys, lock_feed
from app.schemas.news import NewsItemOut


def _scope(viewer: User | None):
    if viewer is not None and viewer.role == "admin":
        return true()
    public = User.role == "admin"
    return public if viewer is None else or_(public, Source.user_id == viewer.id)


def _category():
    return case((User.role == "admin", "university"), else_="external")


def visible_sources(db, viewer, skip, limit):
    stmt = (select(Source.id, Source.title, _category().label("category"))
            .join(User, User.id == Source.user_id).where(_scope(viewer))
            .order_by(Source.id).offset(skip).limit(limit))
    return db.execute(stmt).mappings().all()


def _hidden_match(url, guid, link):
    return and_(GlobalHiddenRSS.feed_url == url, or_(
        GlobalHiddenRSS.external_id == guid,
        and_(GlobalHiddenRSS.link.is_not(None), GlobalHiddenRSS.link != "", GlobalHiddenRSS.link == link)
    ))


def _records(viewer: User | None, hidden: bool = False):
    match = _hidden_match(Source.url, NewsItem.external_id, NewsItem.link)
    blocked = exists().where(match)
    # Keep exact legacy personal hides for their owner without propagating
    # them to other subscriptions or reducing what a moderator can moderate.
    personal_blocked = false()
    if viewer is not None and viewer.role != "admin":
        personal_blocked = exists().where(
            Source.user_id == viewer.id,
            HiddenNews.user_id == viewer.id,
            HiddenNews.source_id == NewsItem.source_id,
            HiddenNews.external_id == NewsItem.external_id,
        ).correlate(Source, NewsItem)
    rss_hidden_at = select(func.min(GlobalHiddenRSS.hidden_at)).where(match).correlate(Source, NewsItem).scalar_subquery()
    rss = (select(literal("rss").label("kind"), NewsItem.id, _category().label("category"),
                  Source.id.label("source_id"), Source.title.label("source_title"),
                  NewsItem.external_id, NewsItem.title, NewsItem.summary, NewsItem.link,
                  NewsItem.published_at, NewsItem.created_at, rss_hidden_at.label("hidden_at"),
                  cast(None, Text).label("cover_data_url"), literal(False).label("editable"))
           .select_from(NewsItem).join(Source, Source.id == NewsItem.source_id)
           .join(User, User.id == Source.user_id)
           .where(_scope(viewer), blocked if hidden else and_(~blocked, ~personal_blocked)))
    posts = (select(literal("post"), Post.id, literal("university"), cast(None, Integer),
                    literal("Новости университета"), cast(None, Text), Post.title,
                    Post.content_html, cast(None, Text), Post.published_at, Post.created_at,
                    Post.moderation_hidden_at, Post.cover_data_url,
                    (Post.user_id == viewer.id) if viewer is not None and viewer.role == "admin" else literal(False))
             .join(User, User.id == Post.user_id)
             .where(User.role == "admin", Post.published_at.is_not(None),
                    Post.moderation_hidden == (true() if hidden else false())))
    return union_all(rss, posts).subquery()


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _item(row, detail=False):
    data = dict(row)
    if data["kind"] == "post":
        html = data["summary"]
        if detail:
            data["content_html"] = html
        parser = _PlainText()
        parser.feed(html)
        parser.close()
        data["summary"] = " ".join(" ".join(parser.parts).split())
    return NewsItemOut(**data)


def page(db, viewer, *, limit, offset, hidden=False, source_id=None, search=None, category=None):
    records = _records(viewer, hidden)
    stmt = select(records)
    if source_id is not None:
        accessible = db.scalar(select(Source.id).join(User, User.id == Source.user_id)
                               .where(Source.id == source_id, _scope(viewer)))
        if accessible is None:
            raise HTTPException(404, "Источник не найден")
        stmt = stmt.where(records.c.source_id == source_id)
    if category:
        stmt = stmt.where(records.c.category == category)
    if search and search.strip():
        needle = search.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        stmt = stmt.where(or_(records.c.title.ilike("%" + needle + "%", escape="!"),
                              records.c.summary.ilike("%" + needle + "%", escape="!")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    date = records.c.hidden_at if hidden else records.c.published_at
    rows = db.execute(stmt.order_by(date.desc(), records.c.kind, records.c.id.desc())
                      .limit(limit).offset(offset)).mappings()
    return {"items": [_item(row) for row in rows], "total": total, "limit": limit, "offset": offset}


def detail(db, viewer, kind, item_id):
    records = _records(viewer)
    row = db.execute(select(records).where(records.c.kind == kind, records.c.id == item_id)).mappings().first()
    if row is None:
        raise HTTPException(404, "Новость не найдена")
    return _item(row, detail=True)


def _rss_group(db: Session, url: str, guid: str, link: str):
    """Close the currently known feed identity over GUID/link and stored hide aliases.
    Caller holds feed transaction lock. Identical links in other feeds never match.
    """
    source_ids = select(Source.id).where(Source.url == url)
    guids = {guid}
    links = {link} if link else set()
    for _ in range(100):
        hidden = db.scalars(select(GlobalHiddenRSS).where(GlobalHiddenRSS.feed_url == url,
                      or_(GlobalHiddenRSS.external_id.in_(guids), GlobalHiddenRSS.link.in_(links)))).all()
        copies = db.scalars(select(NewsItem).where(NewsItem.source_id.in_(source_ids),
                      or_(NewsItem.external_id.in_(guids), NewsItem.link.in_(links)))).all()
        more_guids = guids | {x.external_id for x in [*hidden,*copies]}
        more_links = links | {x.link for x in [*hidden,*copies] if x.link}
        if guids == more_guids and links == more_links:
            return source_ids, hidden, copies
        guids,links=more_guids,more_links
    raise HTTPException(409,"Слишком много связанных записей; операция не выполнена")


def moderate(db: Session, kind: str, item_id: int, hide: bool):
    if kind == "post":
        post = db.scalar(select(Post).join(User, User.id == Post.user_id)
                         .where(Post.id == item_id, User.role == "admin", Post.published_at.is_not(None)).with_for_update(of=Post))
        if post is None:
            raise HTTPException(404, "Публикация не найдена")
        post.moderation_hidden = hide
        if hide and post.moderation_hidden_at is None:
            post.moderation_hidden_at = datetime.now(timezone.utc)
        elif not hide:
            post.moderation_hidden_at = None
        db.commit()
        return
    row = db.execute(select(Source.url, NewsItem.external_id, NewsItem.link).join(NewsItem, NewsItem.source_id == Source.id)
                     .where(NewsItem.id == item_id)).first()
    if row is None:
        raise HTTPException(404, "Новость не найдена")
    # Length-prefixing separates the two fields even for arbitrary GUIDs.
    url, guid, link = row
    lock_feed(db, url)
    if db.get(NewsItem, item_id) is None:
        raise HTTPException(404, "Новость не найдена")
    _, hidden, copies = _rss_group(db,url,guid,link)
    if not hide:
        for record in hidden:
            db.delete(record)
    else:
        # One GUID + hashed alias per known alternative URL. This prevents
        # differing GUIDs or changed links from fracturing a moderation group.
        existing = {record.key for record in hidden}
        for item in copies:
            for key in entry_keys(url,item.external_id,item.link):
                if key not in existing:
                    db.add(GlobalHiddenRSS(key=key,feed_url=url,external_id=item.external_id,link=item.link or None))
                    existing.add(key)
    db.commit()


def permanent_delete(db: Session, kind: str, item_id: int):
    """Delete only globally hidden materials, never visible content."""
    if kind == "post":
        post = db.scalar(select(Post).join(User, User.id == Post.user_id)
                         .where(Post.id == item_id, User.role == "admin", Post.published_at.is_not(None))
                         .with_for_update(of=Post))
        if post is None:
            raise HTTPException(404, "Публикация не найдена")
        if not post.moderation_hidden:
            raise HTTPException(409, "Сначала скройте публикацию")
        db.delete(post)
        db.commit()
        return
    row = db.execute(select(Source.url, NewsItem.external_id, NewsItem.link).join(NewsItem, NewsItem.source_id == Source.id)
                     .where(NewsItem.id == item_id)).first()
    if row is None:
        raise HTTPException(404, "Новость не найдена")
    url, guid, link = row
    lock_feed(db, url)
    if db.get(NewsItem, item_id) is None:
        raise HTTPException(404, "Новость не найдена")
    # This exact item must already be hidden; do not allow an unseen visible
    # article to grant access to deletion merely via a transitive alias.
    if db.scalar(select(GlobalHiddenRSS.key).where(_hidden_match(url,guid,link)).limit(1)) is None:
        raise HTTPException(409, "Сначала скройте новость")
    source_ids, hidden, copies = _rss_group(db,url,guid,link)
    # Refuse deletion rather than deleting any currently visible related copy.
    if any(not any(record.external_id==item.external_id or (record.link and record.link==item.link)
                   for record in hidden) for item in copies):
        raise HTTPException(409,"Сначала скройте все связанные новости")
    keys = set()
    for item in [*copies,*hidden]:
        keys.update(entry_keys(url, item.external_id, item.link or ""))
    for key in keys:
        if db.get(DeletedRSS, key) is None:
            db.add(DeletedRSS(key=key))
    # Old per-user hides may have survived migration. They contain only identity, but
    # should not keep a full duplicate URL/GUID when the global tombstone is created.
    db.execute(delete(HiddenNews).where(HiddenNews.source_id.in_(source_ids), HiddenNews.external_id.in_({item.external_id for item in copies})))
    for item in copies:
        db.delete(item)
    for record in hidden:
        db.delete(record)
    db.commit()
