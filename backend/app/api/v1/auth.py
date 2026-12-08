"""HTTP routes for user registration and login."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from app.models import User
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.session import get_db
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserProfile
from app.services import user_service
from app.services.user_service import DuplicateUserError

logger: logging.Logger = logging.getLogger(__name__)
router: APIRouter = APIRouter()


@router.post("/register", response_model=UserProfile, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> UserProfile:
    """Register a user and return only public profile fields."""
    try:
        user: User = user_service.register_user(
            db,
            email=str(payload.email),
            password=payload.password.get_secret_value(),
        )
    except DuplicateUserError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from error
    logger.info("[INFO] Registration request completed")
    return user_service.to_user_profile(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate by email and return a Bearer access token."""
    user: User | None = user_service.login_user(
        db,
        login=str(payload.login),
        password=payload.password.get_secret_value(),
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect login or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token: str = create_access_token(user.id)
    return TokenResponse(access_token=access_token)
