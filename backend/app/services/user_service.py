"""Database operations for registration, login, and user profile lookup."""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import get_password_hash, verify_password
from app.models import User
from app.schemas.user import UserProfile

logger: logging.Logger = logging.getLogger(__name__)


class DuplicateUserError(Exception):
    """Raised when an email address is already registered."""


def register_user(db: Session, email: str, password: str) -> User:
    """Create a user using only columns present in the initial migration."""
    normalized_email: str = email.strip().lower()
    existing_user: Optional[User] = db.query(User).filter(User.email == normalized_email).first()
    if existing_user is not None:
        raise DuplicateUserError("Email is already registered")

    new_user: User = User(
        email=normalized_email,
        password_hash=get_password_hash(password),
    )
    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
    except IntegrityError as error:
        db.rollback()
        sqlstate: Optional[str] = getattr(error.orig, "sqlstate", None)
        if sqlstate is None:
            sqlstate = getattr(error.orig, "pgcode", None)
        if sqlstate == "23505":
            raise DuplicateUserError("Email is already registered") from error
        logger.error("[ERROR] Registration transaction failed: %s", type(error).__name__)
        raise
    except Exception as error:
        db.rollback()
        logger.error("[ERROR] Registration transaction failed: %s", type(error).__name__)
        raise
    logger.info("[INFO] Registered user id=%s", new_user.id)
    return new_user


def login_user(db: Session, login: str, password: str) -> Optional[User]:
    """Return the user if the email login and password are valid."""
    normalized_email: str = login.strip().lower()
    user: Optional[User] = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not verify_password(password, user.password_hash):
        logger.info("[INFO] Rejected a login with invalid credentials")
        return None
    logger.info("[INFO] Authenticated user id=%s", user.id)
    return user


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """Find one user by the integer primary key from the migration."""
    user: Optional[User] = db.query(User).filter(User.id == user_id).first()
    return user


def to_user_profile(user: User) -> UserProfile:
    """Build the public profile without password or password_hash."""
    profile: UserProfile = UserProfile(
        id=user.id,
        email=user.email,
        role=user.role,
        created_at=user.created_at,
    )
    return profile
