"""Pydantic request and response schemas for authentication."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, EmailStr, SecretStr, field_validator


class RegisterRequest(BaseModel):
    """Validated input for account registration."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_registration_password(cls, value: SecretStr) -> SecretStr:
        """Require a password length suitable for password-based authentication."""
        password: str = value.get_secret_value()
        if len(password) < 8 or len(password) > 128:
            raise ValueError("Password must contain between 8 and 128 characters")
        return value


class LoginRequest(BaseModel):
    """Validated input; the login identifier is the account email."""

    model_config = ConfigDict(extra="forbid")

    login: EmailStr
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_login_password(cls, value: SecretStr) -> SecretStr:
        """Reject empty or excessively long password input."""
        password: str = value.get_secret_value()
        if len(password) < 1 or len(password) > 128:
            raise ValueError("Password must contain between 1 and 128 characters")
        return value


class TokenResponse(BaseModel):
    """OAuth-style access-token response."""

    access_token: str
    token_type: str = "bearer"
