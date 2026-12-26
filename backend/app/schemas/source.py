"""Pydantic-схемы для RSS-источников."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class SourceCreate(BaseModel):
    """Тело запроса на добавление источника."""

    # HttpUrl отсекает не-http(s) схемы и мусорные строки до обращения к сети
    url: HttpUrl
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None,max_length=500)


class SourceUpdate(BaseModel):
    """Тело запроса на частичное обновление источника."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    # В init.sql у sources нет is_active, допустимые значения status по схеме: active | disabled
    description: Optional[str] = Field(default=None, max_length=500)
    status: Optional[Literal["active", "disabled"]] = None

    @model_validator(mode="after")
    def check_not_empty(self) -> "SourceUpdate":
        """Запрещает пустой PATCH: должно быть передано хотя бы одно поле."""
        if self.title is None and self.status is None and self.description is None:
            raise ValueError("Нужно передать title или status")
        return self


class SourceRead(BaseModel):
    """Источник в ответе API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    title: Optional[str] = None
    status: str
    description: str = ""
    last_poll_failed: bool = False
    last_parsed_at: Optional[datetime] = None
    created_at: datetime
