from typing import Literal

from fastapi import Depends

from app.api.products import like
from app.api.router import JsonRouter
from app.auth.context import Context, get_context, require_manager
from app.db import row, rows
from app.errors import AppError, not_found
from app.schemas.requests import AccountIn, normalize_phone

router = JsonRouter(prefix="/accounts", tags=["accounts"])

_COLUMNS = "id, customer_name, phone, type, balance, status, home_store_id, created_at"


def _check_home_store(ctx: Context, body: AccountIn) -> None:
    if body.home_store_id is not None and body.home_store_id not in ctx.allowed_store_ids:
        raise AppError(400, "invalid_store", "The home store does not exist")


@router.get("")
def list_accounts(
    q: str = "",
    type: Literal["retail", "wholesale"] | None = None,
    status: Literal["1", "2"] | None = None,
    ctx: Context = Depends(get_context),
) -> list[dict]:
    with ctx.db() as conn:
        return rows(
            conn,
            f"SELECT {_COLUMNS} FROM accounts WHERE (customer_name ILIKE :q OR phone LIKE :q) "
            "AND (CAST(:type AS text) IS NULL OR type = :type) "
            "AND (CAST(:status AS smallint) IS NULL OR status = :status) ORDER BY customer_name",
            q=like(q.strip()),
            type=type,
            status=int(status) if status else None,
        )


@router.get("/lookup")
def lookup_account(phone: str, ctx: Context = Depends(get_context)) -> dict:
    try:
        number = normalize_phone(phone)
    except ValueError as exc:
        raise AppError(422, "validation_error", str(exc)) from exc
    with ctx.db() as conn:
        account = row(conn, f"SELECT {_COLUMNS} FROM accounts WHERE phone = :phone", phone=number)
    if account is None:
        raise not_found("Customer")
    return account


@router.post("", status_code=201)
def create_account(body: AccountIn, ctx: Context = Depends(require_manager)) -> dict:
    _check_home_store(ctx, body)
    with ctx.db() as conn:
        return row(
            conn,
            "INSERT INTO accounts (org_id, home_store_id, customer_name, phone, type, status, owner_id) "
            f"VALUES (:org, :home_store_id, :customer_name, :phone, :type, :status, :user) RETURNING {_COLUMNS}",
            org=ctx.org_id,
            user=ctx.user_id,
            **body.model_dump(),
        )


@router.put("/{account_id}")
def update_account(account_id: int, body: AccountIn, ctx: Context = Depends(require_manager)) -> dict:
    """The balance is not editable: only credit bills change it."""
    with ctx.db() as conn:
        current = row(conn, "SELECT home_store_id FROM accounts WHERE id = :id", id=account_id)
        if current is None:
            raise not_found("Customer")
        if body.home_store_id != current["home_store_id"]:
            _check_home_store(ctx, body)
        return row(
            conn,
            "UPDATE accounts SET customer_name = :customer_name, phone = :phone, type = :type, status = :status, "
            f"home_store_id = :home_store_id WHERE id = :id RETURNING {_COLUMNS}",
            id=account_id,
            **body.model_dump(),
        )
