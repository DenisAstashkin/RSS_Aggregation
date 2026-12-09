"""HTTP route for the authenticated user's profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models import User
from app.schemas.user import UserProfile
from app.services import user_service

router: APIRouter = APIRouter()


@router.get("/me", response_model=UserProfile)
def get_my_profile(current_user: User = Depends(get_current_user)) -> UserProfile:
    """Return the authenticated user's public profile."""
    return user_service.to_user_profile(current_user)
