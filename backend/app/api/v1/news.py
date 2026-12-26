"""University feed (public), personal subscriptions and global moderator controls."""
from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import optional_viewer, require_moderator
from app.db.session import get_db
from app.models import User
from app.schemas.news import Category, FeedSource, NewsItemOut, NewsListOut
from app.services import news_service


def _private_response(response: Response) -> None:
    # The same URL may serve a guest, a subscription owner or a moderator.
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"


router = APIRouter(dependencies=[Depends(_private_response)])


@router.get("", response_model=NewsListOut)
def list_news(source_id: int | None = Query(None, ge=1), search: str | None = Query(None, max_length=200),
              category: Category | None = None, limit: int = Query(20, ge=1, le=100),
              offset: int = Query(0, ge=0), db: Session = Depends(get_db),
              viewer: User | None = Depends(optional_viewer)):
    return news_service.page(db, viewer, source_id=source_id, search=search, category=category,
                             limit=limit, offset=offset)


@router.get("/sources", response_model=list[FeedSource])
def sources(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
            db: Session = Depends(get_db), viewer: User | None = Depends(optional_viewer)):
    return news_service.visible_sources(db, viewer, skip, limit)


@router.get("/hidden", response_model=NewsListOut)
def hidden(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
           db: Session = Depends(get_db), moderator: User = Depends(require_moderator)):
    return news_service.page(db, moderator, hidden=True, limit=limit, offset=offset)


@router.get("/{news_id}", response_model=NewsItemOut)
def rss_detail(news_id: int = Path(ge=1), db: Session = Depends(get_db),
               viewer: User | None = Depends(optional_viewer)):
    return news_service.detail(db, viewer, "rss", news_id)


@router.get("/posts/{post_id}", response_model=NewsItemOut)
def post_detail(post_id: int = Path(ge=1), db: Session = Depends(get_db),
                viewer: User | None = Depends(optional_viewer)):
    return news_service.detail(db, viewer, "post", post_id)


def _moderate(kind, hide):
    def action(item_id: int = Path(ge=1), db: Session = Depends(get_db),
               moderator: User = Depends(require_moderator)) -> Response:
        news_service.moderate(db, kind, item_id, hide)
        return Response(status_code=204)
    return action


for kind, path in (("rss", "/{item_id}/hide"), ("post", "/posts/{item_id}/hide")):
    for hide, method in ((True, "POST"), (False, "DELETE")):
        router.add_api_route(path, _moderate(kind, hide), methods=[method], status_code=204,
                             name=f"{'hide' if hide else 'restore'}_{kind}")


def _permanent(kind):
    def action(item_id: int = Path(ge=1), db: Session = Depends(get_db),
               moderator: User = Depends(require_moderator)) -> Response:
        news_service.permanent_delete(db, kind, item_id)
        return Response(status_code=204)
    return action


for kind, path in (("rss", "/{item_id}/permanent"), ("post", "/posts/{item_id}/permanent")):
    router.add_api_route(path, _permanent(kind), methods=["DELETE"], status_code=204,
                         name=f"permanent_delete_{kind}")
