from fastapi import Depends

from app.api.router import JsonRouter
from app.auth.context import Context, get_context, require_manager
from app.db import row, rows, scalar
from app.errors import not_found
from app.schemas.requests import PriceIn

router = JsonRouter(prefix="/pricebooks", tags=["pricebooks"])


@router.get("")
def list_pricebooks(ctx: Context = Depends(get_context)) -> list[dict]:
    with ctx.db() as conn:
        return rows(
            conn,
            "SELECT b.id, b.store_id, s.name AS store_name, b.name, b.is_default "
            "FROM pricebooks b JOIN stores s ON s.id = b.store_id ORDER BY b.store_id, b.id",
        )


@router.get("/{pricebook_id}/items")
def list_items(pricebook_id: int, include_unpriced: bool = False, ctx: Context = Depends(get_context)) -> list[dict]:
    """Prices in one pricebook. include_unpriced also lists catalog products this store does not sell yet."""
    with ctx.db() as conn:
        if scalar(conn, "SELECT 1 FROM pricebooks WHERE id = :id", id=pricebook_id) is None:
            raise not_found("Pricebook")
        items = rows(
            conn,
            "SELECT p.id AS product_id, p.name, p.sku, c.name AS category, p.unit_size, i.price, p.cost_price, "
            "i.price - p.cost_price AS margin "
            "FROM products p JOIN categories c ON c.id = p.category_id "
            "LEFT JOIN pricebook_items i ON i.product_id = p.id AND i.pricebook_id = :id "
            "WHERE p.is_active AND (i.id IS NOT NULL OR :unpriced) ORDER BY p.name",
            id=pricebook_id,
            unpriced=include_unpriced,
        )
    if ctx.is_staff:
        for item in items:
            del item["cost_price"], item["margin"]
    return items


@router.put("/{pricebook_id}/items/{product_id}")
def set_price(pricebook_id: int, product_id: int, body: PriceIn, ctx: Context = Depends(require_manager)) -> dict:
    store_id = ctx.require_single_store()
    with ctx.db() as conn:
        if scalar(conn, "SELECT 1 FROM pricebooks WHERE id = :id", id=pricebook_id) is None:
            raise not_found("Pricebook")
        if scalar(conn, "SELECT 1 FROM products WHERE id = :id AND is_active", id=product_id) is None:
            raise not_found("Product")
        return row(
            conn,
            "INSERT INTO pricebook_items (org_id, store_id, pricebook_id, product_id, price) "
            "VALUES (:org, :store, :book, :product, :price) "
            "ON CONFLICT (pricebook_id, product_id) DO UPDATE SET price = EXCLUDED.price "
            "RETURNING pricebook_id, product_id, price",
            org=ctx.org_id,
            store=store_id,
            book=pricebook_id,
            product=product_id,
            price=body.price,
        )
