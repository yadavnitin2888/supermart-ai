"""Checks AI-written SQL before it runs. The database roles enforce the same limits a second time."""

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.ai.agents.db_agent.catalog import load_catalog, staff_hidden_columns

MAX_ROWS = 200

# Statements and clauses that change something, lock rows or write a table.
_FORBIDDEN = (
    exp.DML,
    exp.DDL,
    exp.Alter,
    exp.Command,
    exp.Copy,
    exp.Drop,
    exp.Into,
    exp.Lock,
    exp.Merge,
    exp.Set,
    exp.TruncateTable,
)
# Functions sqlglot has no class for. Everything else it does not know (pg_*, set_config, dblink, ...) is refused.
_PLAIN_FUNCTIONS = {"to_char", "age", "date_part", "make_date", "nullif", "btrim", "justify_days", "percent_rank"}
_REFUSED_FUNCTIONS = {"current_setting", "current_user", "session_user", "current_role", "current_schema"}


class GuardError(Exception):
    """kind: 'write' (never allowed), 'hidden' (not for this role), 'invalid' (the model may try again)."""

    def __init__(self, kind: str, reason: str):
        super().__init__(reason)
        self.kind = kind
        self.reason = reason


def _is_select(node: exp.Expression) -> bool:
    return isinstance(node, exp.Select | exp.SetOperation)


def guard_sql(sql: str, role: str) -> str:
    """Return the SQL to run, without comments and with a row limit. Raises GuardError."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except SqlglotError as exc:
        raise GuardError("invalid", f"not valid PostgreSQL: {str(exc)[:200]}") from exc
    if len(statements) != 1:
        raise GuardError("write" if len(statements) > 1 else "invalid", "exactly one statement is allowed")
    tree = statements[0]
    if isinstance(tree, exp.Subquery):
        tree = tree.unnest()
    if not _is_select(tree):
        raise GuardError("write", "only SELECT is allowed")
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN) and not _is_select(node):
            raise GuardError("write", f"{node.key} is not allowed")

    _check_tables(tree, role)
    _check_functions(tree)
    _check_columns(tree, role)

    limit = tree.args.get("limit")
    value = limit.expression if isinstance(limit, exp.Limit) else None
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= MAX_ROWS):
        tree = tree.limit(MAX_ROWS)
    return tree.sql(dialect="postgres", pretty=True, comments=False)


def _check_tables(tree: exp.Expression, role: str) -> None:
    allowed = set(load_catalog()["tables"])
    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    used = set()
    for table in tree.find_all(exp.Table):
        if isinstance(table.this, exp.Func):  # FROM generate_series(...): checked with the functions
            continue
        name = table.name.lower()
        if table.db or table.catalog:
            raise GuardError("invalid", f"schema prefixes are not allowed: {table.sql()}")
        if name not in allowed and name not in ctes:
            raise GuardError("invalid", f"unknown table {name}")
        used.add(name)
    # Price x quantity sold would rebuild the revenue that staff may not see.
    if role == "staff" and {"pricebook_items", "order_items"} <= used:
        raise GuardError("hidden", "staff may not combine prices with sales")


def _check_functions(tree: exp.Expression) -> None:
    for function in tree.find_all(exp.Func):
        name = function.sql_name().lower()
        if isinstance(function, exp.Anonymous | exp.AnonymousAggFunc):
            name = function.name.lower()
            if name not in _PLAIN_FUNCTIONS:
                raise GuardError("invalid", f"function {name} is not allowed")
        if name in _REFUSED_FUNCTIONS:
            raise GuardError("invalid", f"function {name} is not allowed")


def _check_columns(tree: exp.Expression, role: str) -> None:
    for column in tree.find_all(exp.Column):
        name = column.name.lower()
        if name == "password_hash":
            raise GuardError("hidden", "password_hash is never available")
        if role == "staff" and name in staff_hidden_columns():
            raise GuardError("hidden", f"{name} is not available for staff")
