"""Runs guarded SQL: ai_readonly login, role views, read-only transaction, RLS scope, 5 second timeout."""

from sqlalchemy.exc import DBAPIError

from app.ai.state import UserInfo, scope_of
from app.db import ai_scoped


class QueryError(Exception):
    """Database error, shortened so it can go back to the model."""


def execute(sql: str, user: UserInfo, store_ids: list[int]) -> tuple[list[str], list[tuple]]:
    """Column names and rows. exec_driver_sql, because ':' in the SQL is not a parameter."""
    try:
        with ai_scoped(scope_of(user, store_ids)) as conn:
            result = conn.exec_driver_sql(sql.replace("%", "%%"), {})
            return list(result.keys()), [tuple(r) for r in result]
    except DBAPIError as exc:
        raise QueryError(str(exc.orig).strip()[:300]) from exc
