from fastapi import Depends
from sqlalchemy import text

from app.api.router import JsonRouter
from app.auth.context import Context, get_context
from app.config import now
from app.db import rows, scalar
from app.errors import AppError, not_found
from app.schemas.requests import MovementIn

router = JsonRouter(prefix="/inventory", tags=["inventory"])

# The user types a positive quantity; the reason decides the direction. 'adjustment' is signed.
_DIRECTION = {"purchase": 1, "return": 1, "transfer_in": 1, "damage": -1, "transfer_out": -1}


@router.get("/locations")
def list_locations(ctx: Context = Depends(get_context)) -> list[dict]:
    with ctx.db() as conn:
        return rows(
            conn,
            "SELECT l.id, l.store_id, s.name AS store_name, l.name, l.is_sale_location "
            "FROM locations l JOIN stores s ON s.id = l.store_id ORDER BY l.store_id, l.id",
        )


@router.get("")
def list_inventory(
    location_id: int | None = None, low_stock: bool = False, ctx: Context = Depends(get_context)
) -> list[dict]:
    """One row per product and store. location_id keeps only products stored there."""
    with ctx.db() as conn:
        return rows(
            conn,
            """
            SELECT k.store_id, s.name AS store_name, k.product_id, p.name, p.sku, c.name AS category,
                   k.quantity, k.reorder_level, k.is_low_stock,
                   (SELECT json_agg(json_build_object('location_id', l.id, 'name', l.name,
                                                      'quantity', COALESCE(i.quantity, 0)) ORDER BY l.id)
                    FROM locations l
                    LEFT JOIN inventory i ON i.location_id = l.id AND i.product_id = k.product_id
                    WHERE l.store_id = k.store_id) AS locations
            FROM store_stock k
            JOIN products p ON p.id = k.product_id
            JOIN categories c ON c.id = p.category_id
            JOIN stores s ON s.id = k.store_id
            WHERE (k.is_low_stock OR NOT :low)
              AND (CAST(:location AS bigint) IS NULL OR EXISTS (
                SELECT 1 FROM inventory i WHERE i.location_id = :location AND i.product_id = k.product_id
                  AND i.store_id = k.store_id))
            ORDER BY p.name, k.store_id
            """,
            low=low_stock,
            location=location_id,
        )


@router.get("/movements")
def list_movements(product_id: int, ctx: Context = Depends(get_context)) -> list[dict]:
    with ctx.db() as conn:
        return rows(
            conn,
            "SELECT m.id, m.change_qty, m.reason, m.note, m.created_at, l.name AS location, s.name AS store_name, "
            "u.name AS created_by FROM inventory_movements m JOIN locations l ON l.id = m.location_id "
            "JOIN stores s ON s.id = m.store_id JOIN users u ON u.id = m.created_by "
            "WHERE m.product_id = :product ORDER BY m.created_at DESC, m.id DESC LIMIT 100",
            product=product_id,
        )


@router.post("/movements", status_code=201)
def add_movement(body: MovementIn, ctx: Context = Depends(get_context)) -> dict:
    store_id = ctx.require_single_store()
    if body.quantity == 0 or (body.quantity < 0 and body.reason != "adjustment"):
        raise AppError(422, "validation_error", "Quantity must be more than 0")
    change = body.quantity * _DIRECTION.get(body.reason, 1)
    with ctx.db() as conn:
        if scalar(conn, "SELECT 1 FROM locations WHERE id = :id", id=body.location_id) is None:
            raise not_found("Location")
        product = scalar(conn, "SELECT name FROM products WHERE id = :id AND is_active", id=body.product_id)
        if product is None:
            raise not_found("Product")
        params = {
            "org": ctx.org_id,
            "store": store_id,
            "product": body.product_id,
            "location": body.location_id,
            "qty": change,
            "reason": body.reason,
            "note": body.note or None,
            "at": now(),
            "user": ctx.user_id,
        }
        conn.execute(
            text(
                "INSERT INTO inventory_movements (org_id, store_id, product_id, location_id, change_qty, reason, "
                "note, created_at, created_by) "
                "VALUES (:org, :store, :product, :location, :qty, :reason, :note, :at, :user)"
            ),
            params,
        )
        quantity = scalar(
            conn,
            "INSERT INTO inventory (org_id, store_id, product_id, location_id, quantity, updated_at) "
            "VALUES (:org, :store, :product, :location, :qty, :at) "
            "ON CONFLICT (product_id, location_id) DO UPDATE "
            "SET quantity = inventory.quantity + EXCLUDED.quantity, updated_at = EXCLUDED.updated_at "
            "RETURNING quantity",
            **params,
        )
        if change < 0 and quantity < 0:
            raise AppError(409, "not_enough_stock", f"{product}: only {quantity - change} available here")
    return {"product_id": body.product_id, "location_id": body.location_id, "quantity": quantity}
