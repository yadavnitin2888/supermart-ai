from fastapi import Depends

from app.api.router import JsonRouter
from app.auth.context import Context, get_context, require_manager
from app.db import row, rows, scalar
from app.errors import not_found
from app.schemas.requests import ProductIn

router = JsonRouter(tags=["products"])

_SELECT = """
    SELECT p.id, p.name, p.sku, p.category_id, c.name AS category, p.brand, p.unit_size, p.cost_price,
           p.reorder_level, p.is_age_restricted, p.created_at
    FROM products p JOIN categories c ON c.id = p.category_id
    WHERE p.is_active
"""


def like(value: str) -> str:
    """Escape LIKE wildcards in user input."""
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _visible(ctx: Context, product: dict) -> dict:
    if ctx.is_staff:
        product.pop("cost_price")
    return product


@router.get("/categories")
def list_categories(ctx: Context = Depends(get_context)) -> list[dict]:
    with ctx.db() as conn:
        return rows(conn, "SELECT id, name FROM categories ORDER BY name")


@router.get("/products")
def list_products(q: str = "", category_id: int | None = None, ctx: Context = Depends(get_context)) -> list[dict]:
    with ctx.db() as conn:
        found = rows(
            conn,
            _SELECT + " AND (p.name ILIKE :q OR p.sku ILIKE :q OR p.brand ILIKE :q) "
            "AND (CAST(:category AS bigint) IS NULL OR p.category_id = :category) ORDER BY p.name",
            q=like(q.strip()),
            category=category_id,
        )
    return [_visible(ctx, p) for p in found]


@router.post("/products", status_code=201)
def create_product(body: ProductIn, ctx: Context = Depends(require_manager)) -> dict:
    with ctx.db() as conn:
        product_id = scalar(
            conn,
            "INSERT INTO products (org_id, name, sku, category_id, brand, unit_size, cost_price, reorder_level, "
            "is_age_restricted, created_by) VALUES (:org, :name, :sku, :category_id, :brand, :unit_size, "
            ":cost_price, :reorder_level, :is_age_restricted, :user) RETURNING id",
            org=ctx.org_id,
            user=ctx.user_id,
            **body.model_dump(),
        )
        return row(conn, _SELECT + " AND p.id = :id", id=product_id)


@router.put("/products/{product_id}")
def update_product(product_id: int, body: ProductIn, ctx: Context = Depends(require_manager)) -> dict:
    with ctx.db() as conn:
        updated = scalar(
            conn,
            "UPDATE products SET name = :name, sku = :sku, category_id = :category_id, brand = :brand, "
            "unit_size = :unit_size, cost_price = :cost_price, reorder_level = :reorder_level, "
            "is_age_restricted = :is_age_restricted WHERE id = :id AND is_active RETURNING id",
            id=product_id,
            **body.model_dump(),
        )
        if updated is None:
            raise not_found("Product")
        return row(conn, _SELECT + " AND p.id = :id", id=product_id)


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, ctx: Context = Depends(require_manager)) -> None:
    """Soft delete: old bills still need the product."""
    with ctx.db() as conn:
        deleted = scalar(
            conn,
            "UPDATE products SET is_active = false WHERE id = :id AND is_active RETURNING id",
            id=product_id,
        )
    if deleted is None:
        raise not_found("Product")
