from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, false, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class Post(Base):
    """Собственный пост пользователя (таблица posts)."""

    __tablename__: str = "posts"
    __table_args__ = (Index("ix_posts_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content_html: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        # автообновление updated_at при UPDATE через ORM
        onupdate=func.now(),  
    )

    # NULL means private/draft. Existing personal notes stay private on upgrade.
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cover_data_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    moderation_hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moderation_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    user: Mapped[User] = relationship(back_populates="posts")


# Индекс по дате создания в порядке убывания (DESC), как в миграции
Index("ix_posts_created_at", Post.created_at.desc())
