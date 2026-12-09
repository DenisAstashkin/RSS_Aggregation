"""Pydantic-схемы ленты новостей (блок 5)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NewsItemOut(BaseModel):
    """Новость в ответе API (таблица news_items)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    external_id: str
    title: str
    summary: str
    link: str
    published_at: datetime
    created_at: datetime


class NewsListOut(BaseModel):
    """Страница ленты новостей с пагинацией."""

    items: list[NewsItemOut]
    total: int = Field(ge=0, description="Общее число записей с учётом фильтров")
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
