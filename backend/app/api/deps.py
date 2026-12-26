"""Shared API dependencies, including authenticated-user lookup."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User
from app.services import user_service

logger: logging.Logger = logging.getLogger(__name__)
_bearer_scheme: HTTPBearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Return the database user identified by a valid Bearer access token."""
    unauthorized: HTTPException = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload: dict[str, object] = decode_access_token(credentials.credentials)
        subject_value: object = payload.get("sub")
        if not isinstance(subject_value, str):
            raise unauthorized
        user_id: int = int(subject_value)
    except (JWTError, ValueError, TypeError):
        logger.info("[INFO] Rejected an invalid or expired access token")
        raise unauthorized from None
    user: Optional[User] = user_service.get_user_by_id(db, user_id)
    if user is None:
        logger.info("[INFO] Rejected an access token for a missing user")
        raise unauthorized
    return user


def optional_viewer(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Guests see university news only; invalid supplied credentials never grant a role."""
    return None if credentials is None else get_current_user(credentials, db)


def require_moderator(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Требуются права модератора")
    return current_user
