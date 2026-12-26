"""Role matrix for the real HTTP routes, using only an in-memory test database."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import NewsItem, Source, User
from app.models.news import HiddenNews


@pytest.fixture
def api():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for uid, role in [(1, "admin"), (2, "user"), (3, "user"), (4, "admin")]:
            db.add(User(id=uid, email=f"test{uid}@example.invalid", role=role, password_hash="unused"))
        for idx, uid, url in [(1, 1, "campus"), (2, 2, "personal"), (3, 3, "personal"), (4, 3, "other")]:
            db.add(Source(id=idx, user_id=uid, url=f"https://{url}.invalid/rss", title=url))
            db.add(NewsItem(id=idx, source_id=idx, external_id="same-guid", title=f"R{idx}",
                            summary="news", link="https://example.invalid/read",
                            published_at=datetime.now(timezone.utc)))
        db.commit()
    app = create_app()

    def session():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = session
    with TestClient(app) as client:
        def request(method, url, user=None, data=None):
            headers = {"Authorization": "Bearer " + create_access_token(user)} if user else {}
            return client.request(method, "/api/v1" + url, json=data, headers=headers)
        def seed_legacy_hide(user_id, source_id, external_id):
            with Session(engine) as db:
                db.add(HiddenNews(user_id=user_id, source_id=source_id, external_id=external_id))
                db.commit()
        request.seed_legacy_hide = seed_legacy_hide
        yield request
    engine.dispose()


def titles(api, user, path="/news"):
    res = api("GET", path, user)
    assert res.status_code == 200, res.text
    return {item["title"] for item in res.json()["items"]}


def test_scope_publish_and_direct_links(api):
    payload = {"title":"Новое объявление", "content_html":"<p>Текст</p>"}
    draft = api("POST", "/posts", 1, payload)
    assert draft.status_code == 201
    pid = draft.json()["id"]
    assert titles(api, None) == {"R1"}
    assert api("GET", f"/news/posts/{pid}").status_code == 404
    assert api("POST", "/posts", 2, {**payload, "publish": True}).status_code == 403
    assert api("PATCH", f"/posts/{pid}", 1, {"publish": True}).status_code == 200
    assert titles(api, None) == {"R1", payload["title"]}
    assert titles(api, 2) == {"R1", "R2", payload["title"]}
    assert titles(api, 3, "/news?category=external") == {"R3","R4"}
    assert titles(api, 2, "/news?category=university") == {"R1",payload["title"]}
    assert len(titles(api, 4)) == 5
    assert api("GET","/news/2", 3).status_code == 404
    assert api("GET","/news?source_id=2",3).status_code == 404
    assert {x["id"] for x in api("GET","/news/sources",2).json()} == {1,2}
    assert len(api("GET","/news/sources",4).json()) == 4
    assert api("GET",f"/posts/{pid}",2).status_code == 404  # cannot edit a public post
    assert api("GET",f"/news/posts/{pid}",2).json()["content_html"] == "<p>Текст</p>"
    assert api("POST",f"/news/posts/{pid}/hide",4).status_code == 204
    assert payload["title"] not in titles(api,1)
    assert api("GET",f"/news/posts/{pid}",2).status_code == 404
    assert api("DELETE",f"/news/posts/{pid}/hide",1).status_code == 204
    assert api("PATCH",f"/posts/{pid}",1,{"publish":False}).status_code == 200
    assert api("GET",f"/news/posts/{pid}",1).status_code == 404


def test_global_rss_hides_cover_copies_not_other_feeds(api):
    for method, path in [("GET", "/news/hidden"), ("POST", "/news/2/hide"), ("DELETE", "/news/2/hide")]:
        assert api(method, path, 2).status_code == 403
        assert api(method, path).status_code == 401
    for _ in range(2):
        assert api("POST","/news/2/hide",4).status_code == 204
    assert titles(api,2) == {"R1"}
    assert titles(api,3) == {"R1","R4"}
    assert titles(api,4,"/news/hidden") == {"R2","R3"}
    assert api("GET","/news/3",3).status_code == 404
    for _ in range(2):
        assert api("DELETE","/news/3/hide",1).status_code == 204
    assert titles(api,2) == {"R1","R2"}
    assert titles(api,3) == {"R1","R3","R4"}


def test_permanent_delete_requires_hidden_and_role(api):
    assert api("DELETE","/news/2/permanent",2).status_code == 403
    assert api("DELETE","/news/2/permanent",4).status_code == 409
    assert api("POST","/news/2/hide",4).status_code == 204
    assert api("GET","/news/hidden",4).json()["items"][0]["hidden_at"]
    assert api("DELETE","/news/2/permanent",4).status_code == 204
    assert api("GET","/news/3",3).status_code == 404
    assert api("DELETE","/news/3/hide",4).status_code == 404
    assert api("GET","/news/hidden",4).json()["total"] == 0
    assert titles(api,3) == {"R1","R4"}
    post=api("POST","/posts",1,{"title":"P","content_html":"<p>C</p>","publish":True}).json()
    path=f"/news/posts/{post['id']}"
    assert api("DELETE",path+"/permanent",4).status_code==409
    assert api("POST",path+"/hide",4).status_code==204
    assert api("DELETE",path+"/permanent",4).status_code==204
    assert api("GET", f"/posts/{post['id']}",1).status_code==404


def test_cover_persisted_and_public_editor_permission(api):
    cover="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0xkAAAAASUVORK5CYII="
    payload={"title":"P","content_html":"<p>C</p>","publish":True,"cover_data_url":cover}
    post=api("POST","/posts",1,payload)
    assert post.status_code==201
    pid=post.json()["id"]
    assert api("GET",f"/news/posts/{pid}").json()["cover_data_url"]==cover
    assert api("GET",f"/news/posts/{pid}",1).json()["editable"]
    assert not api("GET",f"/news/posts/{pid}",4).json()["editable"]
    assert api("PATCH",f"/posts/{pid}",1,{"cover_data_url":None}).status_code==200
    assert api("GET",f"/news/posts/{pid}").json()["cover_data_url"] is None
    assert api("PATCH",f"/posts/{pid}",1,{"cover_data_url":"data:image/svg+xml;base64,AAAA"}).status_code==422

def test_legacy_personal_hide_remains_private_to_its_owner(api):
    # A pre-upgrade reader decision must neither reappear for that reader nor
    # become a global moderator decision, even for a shared feed URL and GUID.
    api.seed_legacy_hide(2, 2, "same-guid")
    assert titles(api, 2) == {"R1"}
    assert titles(api, 2, "/news?category=external") == set()
    assert api("GET", "/news/2", 2).status_code == 404
    assert titles(api, 3) == {"R1", "R3", "R4"}
    assert api("GET", "/news/3", 3).status_code == 200
    assert titles(api, 4) == {"R1", "R2", "R3", "R4"}
    assert api("GET", "/news/2", 4).status_code == 200
    assert titles(api, 4, "/news/hidden") == set()
    assert titles(api, None) == {"R1"}
    # Global moderator hide/restore still works; restoring it does not undo
    # the reader's unrelated personal preference.
    assert api("POST", "/news/2/hide", 4).status_code == 204
    assert titles(api, 3) == {"R1", "R4"}
    assert api("DELETE", "/news/2/hide", 4).status_code == 204
    assert titles(api, 2) == {"R1"}
    assert titles(api, 3) == {"R1", "R3", "R4"}
    assert api("POST", "/news/2/hide", 2).status_code == 403
    assert api("DELETE", "/news/2/hide", 2).status_code == 403
