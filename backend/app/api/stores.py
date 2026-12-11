from fastapi import Depends
from sqlalchemy import text

from app.api.router import JsonRouter
from app.auth.context import Context, clear_user_cache, get_context, require_owner
from app.db import row, scalar, set_scope
from app.errors import not_found
from app.schemas.requests import StoreIn

router = JsonRouter(prefix="/stores", tags=["stores"])


@router.get("")
def list_stores(ctx: Context = Depends(get_context)) -> list[dict]:
    return ctx.stores


@router.post("", status_code=201)
def create_store(body: StoreIn, ctx: Context = Depends(require_owner)) -> dict:
    """Create a store that can bill right away: three pricebooks, a sale location and a bill counter."""
    with ctx.db_allowed() as conn:
        store_id = scalar(conn, "SELECT nextval('stores_id_seq')")
        set_scope(conn, ctx.scope.with_stores((*ctx.allowed_store_ids, store_id)))
        params = {"id": store_id, "org": ctx.org_id, **body.model_dump()}
        store = row(
            conn,
            "INSERT INTO stores (id, org_id, name, store_type, city) VALUES (:id, :org, :name, :store_type, :city) "
            "RETURNING id, name, store_type, city, is_active",
            **params,
        )
        conn.execute(
            text(
                "INSERT INTO pricebooks (org_id, store_id, name, is_default) VALUES "
                "(:org, :id, 'Standard', true), (:org, :id, 'Wholesale', false), (:org, :id, 'Retail', false)"
            ),
            params,
        )
        conn.execute(
            text(
                "INSERT INTO locations (org_id, store_id, name, is_sale_location) VALUES "
                "(:org, :id, 'Main shelf', true), (:org, :id, 'Back room', false)"
            ),
            params,
        )
        conn.execute(text("INSERT INTO bill_counters (store_id) VALUES (:id)"), params)
    clear_user_cache()
    return store


@router.put("/{store_id}")
def update_store(store_id: int, body: StoreIn, ctx: Context = Depends(require_owner)) -> dict:
    with ctx.db_allowed() as conn:
        store = row(
            conn,
            "UPDATE stores SET name = :name, store_type = :store_type, city = :city WHERE id = :id "
            "RETURNING id, name, store_type, city, is_active",
            id=store_id,
            **body.model_dump(),
        )
    if store is None:
        raise not_found("Store")
    clear_user_cache()
    return store
