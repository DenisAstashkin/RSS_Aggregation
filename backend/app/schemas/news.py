"""Shared feed representation, with independent positive IDs for posts and RSS."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Kind = Literal["rss", "post"]
Category = Literal["university", "external"]


class FeedSource(BaseModel):
    id: int
    title: str
    category: Category


class NewsItemOut(BaseModel):
    kind: Kind
    id: int
    category: Category
    source_id: int | None
    source_title: str
    external_id: str | None
    title: str
    summary: str
    link: str | None
    published_at: datetime
    created_at: datetime
    content_html: str | None = None
    hidden_at: datetime | None = None
    cover_data_url: str | None = None
    editable: bool = False


class NewsListOut(BaseModel):
    items: list[NewsItemOut]
    total: int
    limit: int
    offset: int
