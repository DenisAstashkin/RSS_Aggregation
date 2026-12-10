"""Public user profile schema that intentionally omits credential fields."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr


class UserProfile(BaseModel):
    """Public fields defined by the users table in the initial migration."""

    id: int
    email: EmailStr
    role: str
    created_at: datetime
