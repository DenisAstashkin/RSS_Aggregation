"""Pydantic-схемы для пользовательских постов/заметок."""
from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PostCreate(BaseModel):
    """Тело запроса на создание поста."""

    title: str = Field(min_length=1, max_length=255)
    content_html: str = Field(min_length=1, max_length=20000)


class PostUpdate(BaseModel):
    """Тело запроса на частичное редактирование поста."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content_html: Optional[str] = Field(default=None, min_length=1, max_length=20000)

    @model_validator(mode="after")
    def check_not_empty(self) -> "PostUpdate":
        """Запрещает пустой PATCH: должно быть передано хотя бы одно поле."""
        if self.title is None and self.content_html is None:
            raise ValueError("Нужно передать title или content_html")
        return self


class PostRead(BaseModel):
    """Пост в ответе API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    content_html: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
