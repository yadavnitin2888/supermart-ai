"""Fast product search for the counter."""

from fastapi import Depends, Query

from app.ai.agents.db_agent.catalog import apply_aliases
from app.api.products import like
from app.api.router import JsonRouter
from app.auth.context import Context, get_context
from app.billing import choose_pricebook
from app.db import rows, scalar

router = JsonRouter(prefix="/billing", tags=["billing"])


@router.get("/products")
def search_products(
    q: str = "",
    ids: list[int] = Query(default=[]),
    account_id: int | None = None,
    pricebook_id: int | None = None,
    ctx: Context = Depends(get_context),
) -> list[dict]:
    """Products priced in the active store. `ids` re-prices a cart after the customer changes."""
    store_id = ctx.require_single_store()
    words = apply_aliases(q).split() or [""]
    matches = " AND ".join(f"(p.name ILIKE :w{i} OR p.sku ILIKE :w{i})" for i in range(len(words)))
    with ctx.db() as conn:
        account_type = scalar(conn, "SELECT type FROM accounts WHERE id = :id", id=account_id)
        return rows(
            conn,
            f"""
            SELECT p.id, p.name, p.sku, p.unit_size, p.is_age_restricted, b.price, k.reorder_level,
                   COALESCE(v.quantity, 0) AS stock
            FROM pricebook_items b
            JOIN products p ON p.id = b.product_id AND p.is_active
            JOIN store_stock k ON k.product_id = p.id AND k.store_id = b.store_id
            LEFT JOIN locations l ON l.store_id = b.store_id AND l.is_sale_location
            LEFT JOIN inventory v ON v.product_id = p.id AND v.location_id = l.id
            WHERE b.pricebook_id = :book AND (cardinality(CAST(:ids AS bigint[])) = 0 OR p.id = ANY(:ids))
              AND {matches}
            ORDER BY (p.name ILIKE :prefix) DESC, p.name LIMIT :limit
            """,
            book=choose_pricebook(conn, ctx, store_id, pricebook_id, account_type),
            ids=ids,
            prefix=like(words[0])[1:],
            limit=max(20, len(ids)),
            **{f"w{i}": like(word) for i, word in enumerate(words)},
        )
