"""Database access. Every query runs inside a transaction that carries the tenant scope for RLS."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache

from sqlalchemy import Connection, Engine, create_engine, text

from app.config import get_settings, today


@dataclass(frozen=True)
class Scope:
    """Who is asking, and which stores they may touch in this transaction."""

    org_id: int
    user_id: int
    role: str
    store_ids: tuple[int, ...]

    def with_stores(self, store_ids: list[int] | tuple[int, ...]) -> "Scope":
        return replace(self, store_ids=tuple(store_ids))

    def settings(self) -> dict[str, str]:
        return {
            "app.org_id": str(int(self.org_id)),
            "app.user_id": str(int(self.user_id)),
            "app.role": self.role,
            "app.store_ids": ",".join(str(int(s)) for s in self.store_ids),
            "app.today": today().isoformat(),
        }


@lru_cache
def app_engine() -> Engine:
    s = get_settings()
    url = s.db_url(s.app_db_user, s.app_db_pass)
    return create_engine(
        url,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        connect_args={"sslmode": "require"},
    )


@lru_cache
def ai_engine() -> Engine:
    s = get_settings()
    url = s.db_url(s.ai_db_user, s.ai_db_pass)
    return create_engine(
        url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        connect_args={"sslmode": "require"},
    )


def set_scope(conn: Connection, scope: Scope) -> None:
    for key, value in scope.settings().items():
        conn.execute(text("SELECT set_config(:key, :value, true)"), {"key": key, "value": value})


@contextmanager
def scoped(scope: Scope) -> Iterator[Connection]:
    """Read-write transaction as app_rw. Commits on success, rolls back on any exception."""
    with app_engine().begin() as conn:
        set_scope(conn, scope)
        yield conn


@contextmanager
def ai_scoped(scope: Scope) -> Iterator[Connection]:
    """Read-only transaction as ai_readonly, limited to the AI views of the user's role.

    Uses SET LOCAL because ai_readonly may not call set_config(). Values are ints, a date and a role
    from a fixed set, so building the statements from strings is safe.
    """
    if scope.role not in ("owner", "admin", "staff"):
        raise ValueError(f"unknown role {scope.role!r}")
    view_set = "staff" if scope.role == "staff" else "admin"
    with ai_engine().connect() as conn, conn.begin() as transaction:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        for key, value in scope.settings().items():
            conn.execute(text(f"SET LOCAL {key} = '{value}'"))
        conn.execute(text(f"SET LOCAL ROLE ai_role_{view_set}"))
        conn.execute(text(f"SET LOCAL search_path = ai_{view_set}"))
        yield conn
        transaction.rollback()


def rows(conn: Connection, query: str, **params: object) -> list[dict]:
    return [dict(r) for r in conn.execute(text(query), params).mappings()]


def row(conn: Connection, query: str, **params: object) -> dict | None:
    found = conn.execute(text(query), params).mappings().first()
    return dict(found) if found else None


def scalar(conn: Connection, query: str, **params: object):
    return conn.execute(text(query), params).scalar()
