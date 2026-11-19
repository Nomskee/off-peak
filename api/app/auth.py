"""Authentication: OAuth 2.0 password-flow style login with JWT access and refresh tokens."""

import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel

JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-secret")
JWT_ALGORITHM = "HS256"
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(hours=24)

USERS = {
    "dispatcher": {"password": "dispatcher123", "role": "dispatcher"},
    "viewer": {"password": "viewer123", "role": "viewer"},
}

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")
router = APIRouter(prefix="/auth", tags=["auth"])


class RefreshRequest(BaseModel):
    refresh_token: str


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _encode(username: str, role: str, token_type: str, ttl: timedelta) -> str:
    payload = {
        "sub": username,
        "role": role,
        "type": token_type,
        "exp": datetime.now(timezone.utc) + ttl,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _token_response(username: str, role: str) -> dict:
    return {
        "access_token": _encode(username, role, "access", ACCESS_TTL),
        "token_type": "bearer",
        "expires_in": int(ACCESS_TTL.total_seconds()),
        "refresh_token": _encode(username, role, "refresh", REFRESH_TTL),
    }


def _decode(token: str, expected_type: str) -> dict:
    """Decode and check a token. Raises 401 if it is invalid, expired or the wrong type."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.InvalidTokenError:
        raise _unauthorized("Invalid or expired token")
    if payload.get("type") != expected_type or payload.get("sub") not in USERS:
        raise _unauthorized("Invalid or expired token")
    return payload


_CREDENTIALS_SCHEMA = {
    "type": "object",
    "properties": {"username": {"type": "string"}, "password": {"type": "string"}},
    "required": ["username", "password"],
}


@router.post(
    "/token",
    summary="Log in (JSON or form-encoded)",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": _CREDENTIALS_SCHEMA},
                "application/x-www-form-urlencoded": {"schema": _CREDENTIALS_SCHEMA},
            },
        }
    },
)
async def login(request: Request) -> dict:
    content_type = request.headers.get("content-type", "")
    try:
        if content_type.startswith("application/json"):
            body = await request.json()
        else:
            body = dict(await request.form())
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    username = body.get("username")
    password = body.get("password")
    user = USERS.get(username) if isinstance(username, str) else None
    if (
        user is None
        or not isinstance(password, str)
        or not hmac.compare_digest(password.encode(), user["password"].encode())
    ):
        raise _unauthorized("Invalid username or password")
    return _token_response(username, user["role"])


@router.post("/refresh", summary="Get a new access token from a refresh token")
def refresh(body: RefreshRequest) -> dict:
    payload = _decode(body.refresh_token, "refresh")
    username = payload["sub"]
    return _token_response(username, USERS[username]["role"])


def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    """Dependency for protected routes: returns {"username", "role"} or raises 401."""
    payload = _decode(token, "access")
    return {"username": payload["sub"], "role": payload["role"]}
