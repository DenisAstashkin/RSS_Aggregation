from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, false, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.news import HiddenNews, NewsItem
    from app.models.user import User


class Source(Base):
    """RSS-источник пользователя (таблица sources)."""

    __tablename__: str = "sources"
    __table_args__ = (
        UniqueConstraint("user_id", "url", name="uq_sources_user_url"),
        Index("ix_sources_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", server_default=text("''")
    )
    description: Mapped[str] = mapped_column(Text, default="", server_default=text("''"), nullable=False)
    last_poll_failed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default=text("'active'")
    )  # 'active' | 'disabled' | 'error'
    last_parsed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="sources")
    news_items: Mapped[list[NewsItem]] = relationship(
        back_populates="source", cascade="all, delete-orphan", passive_deletes=True
    )
    hidden_news: Mapped[list[HiddenNews]] = relationship(
        back_populates="source", cascade="all, delete-orphan", passive_deletes=True
    )
