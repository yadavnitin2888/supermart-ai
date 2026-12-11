"""Turns a request into a verified Context: user from the JWT, stores from the DB, scope from X-Store-Id."""

import time
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import Connection

from app.config import get_settings
from app.db import Scope, app_engine, row, rows, scoped, set_scope
from app.errors import AppError, forbidden

ALGORITHM = "HS256"
CACHE_SECONDS = 60
_cache: dict[int, tuple[float, dict | None]] = {}
_bearer = HTTPBearer(auto_error=False)


def create_token(user: dict) -> str:
    settings = get_settings()
    claims = {
        "sub": str(user["id"]),
        "org_id": user["org_id"],
        "role": user["role"],
        "exp": datetime.now(UTC) + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, ALGORITHM)


def clear_user_cache() -> None:
    """Call after stores, users or store assignments change."""
    _cache.clear()


def load_profile(user_id: int, org_id: int, role: str) -> dict | None:
    """Name, organization and allowed stores. None when the user is missing or deactivated."""
    cached = _cache.get(user_id)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    with app_engine().begin() as conn:
        set_scope(conn, Scope(org_id, user_id, role, ()))
        profile = row(
            conn,
            "SELECT u.name, u.email, o.name AS org_name FROM users u JOIN organizations o ON o.id = u.org_id "
            "WHERE u.id = :id AND u.is_active",
            id=user_id,
        )
        if profile:
            profile["stores"] = rows(conn, "SELECT * FROM auth_allowed_stores(:id)", id=user_id)
    _cache[user_id] = (time.monotonic(), profile)
    return profile


@dataclass(frozen=True)
class Context:
    user_id: int
    org_id: int
    role: str
    name: str
    email: str
    org_name: str
    stores: list[dict]  # allowed stores
    active_store_ids: tuple[int, ...]  # validated subset of allowed, from X-Store-Id
    is_single_store: bool  # the header named one store

    @property
    def is_staff(self) -> bool:
        return self.role == "staff"

    @property
    def allowed_store_ids(self) -> tuple[int, ...]:
        return tuple(s["id"] for s in self.stores)

    @property
    def scope(self) -> Scope:
        return Scope(self.org_id, self.user_id, self.role, self.active_store_ids)

    def db(self) -> AbstractContextManager[Connection]:
        """Transaction limited to the active stores."""
        return scoped(self.scope)

    def db_allowed(self) -> AbstractContextManager[Connection]:
        """Transaction over every allowed store, for pages that manage stores and users."""
        return scoped(self.scope.with_stores(self.allowed_store_ids))

    def require_single_store(self) -> int:
        if len(self.active_store_ids) == 1:
            return self.active_store_ids[0]
        raise AppError(400, "single_store_required", "Please select one store first")


def build_context(user_id: int, org_id: int, role: str, store_header: str) -> Context:
    profile = load_profile(user_id, org_id, role)
    if profile is None:
        raise AppError(401, "unauthorized", "This account is not active")
    allowed = tuple(s["id"] for s in profile["stores"])
    header = store_header.strip().lower()
    if header == "all":
        active = allowed
    elif header.isdecimal():
        if int(header) not in allowed:
            raise forbidden("You do not have access to this store")
        active = (int(header),)
    else:
        raise AppError(400, "bad_store_header", "X-Store-Id must be a store id or 'all'")
    return Context(
        user_id=user_id,
        org_id=org_id,
        role=role,
        name=profile["name"],
        email=profile["email"],
        org_name=profile["org_name"],
        stores=profile["stores"],
        active_store_ids=active,
        is_single_store=header != "all",
    )


def get_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_store_id: str = Header(default="all"),
) -> Context:
    if credentials is None:
        raise AppError(401, "unauthorized", "Please log in")
    try:
        claims = jwt.decode(credentials.credentials, get_settings().jwt_secret, [ALGORITHM])
    except JWTError as exc:
        raise AppError(401, "unauthorized", "Your session has expired. Please log in again") from exc
    return build_context(int(claims["sub"]), claims["org_id"], claims["role"], x_store_id)


def require_manager(ctx: Context = Depends(get_context)) -> Context:
    if ctx.role not in ("owner", "admin"):
        raise forbidden()
    return ctx


def require_owner(ctx: Context = Depends(get_context)) -> Context:
    if ctx.role != "owner":
        raise forbidden()
    return ctx
