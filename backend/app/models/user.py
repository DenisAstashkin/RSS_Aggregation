from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.news import HiddenNews
    from app.models.post import Post
    from app.models.source import Source


class User(Base):
    """Пользователь системы (таблица users)."""

    __tablename__: str = "users"
    __table_args__ = (Index("ix_users_email", "email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="user", server_default=text("'user'")
    )  # 'user' | 'admin'
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # cascade + passive_deletes: удаление пользователя каскадно удаляет связанные записи (ON DELETE CASCADE в БД)
    sources: Mapped[list[Source]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    hidden_news: Mapped[list[HiddenNews]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    posts: Mapped[list[Post]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
