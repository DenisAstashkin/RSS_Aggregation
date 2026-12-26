from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.source import Source
    from app.models.user import User


class NewsItem(Base):
    """Новость, полученная из RSS-ленты (таблица news_items)."""

    __tablename__: str = "news_items"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_news_source_external"),
        Index("ix_news_items_source_id", "source_id"),
        Index("ix_news_items_title", "title"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''")
    )
    link: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    source: Mapped[Source] = relationship(back_populates="news_items")


# Индекс по дате публикации в порядке убывания (DESC), как в миграции: быстрая выдача свежих новостей
Index("ix_news_items_published_at", NewsItem.published_at.desc())


class GlobalHiddenRSS(Base):
    """A feed GUID is shared across subscriptions, independent of database item IDs."""

    __tablename__ = "global_hidden_rss"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    feed_url: Mapped[str] = mapped_column(Text, nullable=False)
    external_id: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    link: Mapped[str | None] = mapped_column(Text, nullable=True)
    hidden_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DeletedRSS(Base):
    """Only hashed identities are retained to prohibit re-import."""
    __tablename__ = "deleted_rss"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)


class HiddenNews(Base):
    """Скрытая пользователем новость, чтобы она не возвращалась при повторном парсинге (таблица hidden_news)."""

    __tablename__: str = "hidden_news"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "source_id", "external_id", name="uq_hidden_user_source_ext"
        ),
        Index("ix_hidden_news_user_source", "user_id", "source_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    hidden_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="hidden_news")
    source: Mapped[Source] = relationship(back_populates="hidden_news")
