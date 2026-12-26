"""Pydantic-схемы для пользовательских постов/заметок."""
from typing import Optional
import base64
import binascii
import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def validate_cover(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    # Do not fetch remote cover URLs or accept active formats such as SVG.
    match = re.fullmatch(r"data:image/(jpeg|png|webp|gif);base64,([A-Za-z0-9+/]+={0,2})", value)
    if not match or len(value)>350_000:
        raise ValueError("Обложка должна быть растровой и не больше 350 КБ в data URL")
    try:
        data = base64.b64decode(match[2], validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Некорректная обложка") from exc
    valid = {"jpeg": data.startswith(b"\xff\xd8"), "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
             "webp": len(data)>12 and data[:4]==b"RIFF" and data[8:12]==b"WEBP",
             "gif": data[:6] in (b"GIF87a", b"GIF89a")}
    if not valid[match[1]]:
        raise ValueError("Тип изображения не соответствует содержимому")
    return value


class PostCreate(BaseModel):
    """Тело запроса на создание поста."""

    cover_data_url: Optional[str] = Field(None,max_length=350000)
    _validate_cover = field_validator("cover_data_url")(validate_cover)
    publish: bool = False
    title: str = Field(min_length=1, max_length=255)
    content_html: str = Field(min_length=1, max_length=20000)


class PostUpdate(BaseModel):
    """Тело запроса на частичное редактирование поста."""

    cover_data_url: Optional[str] = Field(None,max_length=350000)
    _validate_cover = field_validator("cover_data_url")(validate_cover)
    publish: Optional[bool] = None
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content_html: Optional[str] = Field(default=None, min_length=1, max_length=20000)

    @model_validator(mode="after")
    def check_not_empty(self) -> "PostUpdate":
        """Запрещает пустой PATCH: должно быть передано хотя бы одно поле."""
        if self.title is None and self.content_html is None and self.publish is None and "cover_data_url" not in self.model_fields_set:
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
    published_at: Optional[datetime] = None

    cover_data_url: Optional[str] = None
    moderation_hidden: bool = False
