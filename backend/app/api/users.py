from fastapi import Depends
from sqlalchemy import Connection, text

from app.api.router import JsonRouter
from app.auth.context import Context, clear_user_cache, require_owner
from app.auth.passwords import hash_password
from app.db import row, rows, scalar
from app.errors import AppError, not_found
from app.schemas.requests import StoreAssignmentIn, UserIn

router = JsonRouter(prefix="/users", tags=["users"])


def _assign_stores(conn: Connection, ctx: Context, user_id: int, store_ids: list[int]) -> None:
    if not set(store_ids) <= set(ctx.allowed_store_ids):
        raise AppError(400, "invalid_store", "One of the stores does not exist")
    # Keep existing rows: they can hold the user's default pricebook.
    conn.execute(
        text("DELETE FROM user_store_access WHERE user_id = :user AND store_id <> ALL(:stores)"),
        {"user": user_id, "stores": store_ids},
    )
    for store_id in set(store_ids):
        conn.execute(
            text("INSERT INTO user_store_access (user_id, store_id) VALUES (:user, :store) ON CONFLICT DO NOTHING"),
            {"user": user_id, "store": store_id},
        )


@router.get("")
def list_users(ctx: Context = Depends(require_owner)) -> list[dict]:
    with ctx.db_allowed() as conn:
        return rows(
            conn,
            "SELECT u.id, u.name, u.email, u.role, u.is_active, "
            "COALESCE(array_agg(a.store_id ORDER BY a.store_id) FILTER (WHERE a.store_id IS NOT NULL), '{}') "
            "  AS store_ids "
            "FROM users u LEFT JOIN user_store_access a ON a.user_id = u.id GROUP BY u.id ORDER BY u.id",
        )


@router.post("", status_code=201)
def create_user(body: UserIn, ctx: Context = Depends(require_owner)) -> dict:
    with ctx.db_allowed() as conn:
        user = row(
            conn,
            "INSERT INTO users (org_id, name, email, password_hash, role) "
            "VALUES (:org, :name, lower(:email), :hash, :role) RETURNING id, name, email, role, is_active",
            org=ctx.org_id,
            name=body.name,
            email=body.email,
            hash=hash_password(body.password),
            role=body.role,
        )
        _assign_stores(conn, ctx, user["id"], body.store_ids)
    return {**user, "store_ids": sorted(set(body.store_ids))}


@router.put("/{user_id}/stores")
def assign_stores(user_id: int, body: StoreAssignmentIn, ctx: Context = Depends(require_owner)) -> dict:
    with ctx.db_allowed() as conn:
        role = scalar(conn, "SELECT role FROM users WHERE id = :id", id=user_id)
        if role is None:
            raise not_found("User")
        if role == "owner":
            raise AppError(400, "owner_has_all_stores", "An owner always has access to every store")
        _assign_stores(conn, ctx, user_id, body.store_ids)
    clear_user_cache()
    return {"id": user_id, "store_ids": sorted(set(body.store_ids))}
