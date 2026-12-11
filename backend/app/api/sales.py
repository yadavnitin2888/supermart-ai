from datetime import date, timedelta
from typing import Literal

from fastapi import Depends, Header, Query

from app.api.router import JsonRouter
from app.auth.context import Context, get_context, require_manager
from app.billing import BILL_VISIBLE, cancel_bill, create_bill, get_bill, visibility
from app.config import today
from app.db import row, rows, scalar
from app.errors import AppError
from app.schemas.requests import BillIn, CancelIn, PaymentMode

router = JsonRouter(prefix="/sales", tags=["sales"])


@router.get("/summary")
def summary(days: int = Query(30, ge=1, le=366), ctx: Context = Depends(require_manager)) -> dict:
    day = today()
    window = {"start": day - timedelta(days=days - 1), "end": day}
    confirmed = "o.status = 'confirmed' AND o.order_date BETWEEN :start AND :end"
    with ctx.db() as conn:
        totals = row(
            conn,
            "SELECT COALESCE(sum(total_amount), 0) AS revenue, count(*) AS orders, "
            f"COALESCE(round(avg(total_amount), 2), 0) AS avg_order_value FROM sales_orders o WHERE {confirmed}",
            **window,
        )
        by_day = rows(
            conn,
            "SELECT d::date AS day, COALESCE(sum(o.total_amount), 0) AS revenue, count(o.id) AS orders "
            "FROM generate_series(CAST(:start AS date), CAST(:end AS date), interval '1 day') d "
            "LEFT JOIN sales_orders o ON o.order_date = d::date AND o.status = 'confirmed' GROUP BY d ORDER BY d",
            **window,
        )
        top_products = rows(
            conn,
            "SELECT p.id, p.name, sum(i.quantity)::int AS quantity FROM order_items i "
            "JOIN sales_orders o ON o.id = i.order_id JOIN products p ON p.id = i.product_id "
            f"WHERE {confirmed} GROUP BY p.id, p.name ORDER BY quantity DESC, p.name LIMIT 5",
            **window,
        )
        by_store = rows(
            conn,
            "SELECT s.id AS store_id, s.name AS store_name, COALESCE(sum(o.total_amount), 0) AS revenue, "
            "count(o.id) AS orders FROM stores s "
            f"LEFT JOIN sales_orders o ON o.store_id = s.id AND {confirmed} "
            "GROUP BY s.id, s.name ORDER BY revenue DESC",
            **window,
        )
        payment_split = rows(
            conn,
            "SELECT payment_mode, sum(total_amount) AS amount, count(*) AS bills FROM sales_orders "
            "WHERE status = 'confirmed' AND order_date = :day GROUP BY 1 ORDER BY 2 DESC",
            day=day,
        )
        low_stock = scalar(conn, "SELECT count(*) FROM store_stock WHERE is_low_stock")
    return {
        "days": days,
        **totals,
        "today": {
            "revenue": sum(p["amount"] for p in payment_split),
            "orders": sum(p["bills"] for p in payment_split),
            "payment_split": payment_split,
        },
        "by_day": by_day,
        "top_products": top_products,
        "low_stock_count": low_stock,
        "by_store": by_store if len(by_store) > 1 else [],
    }


@router.post("/orders", status_code=201)
def create_order(
    body: BillIn,
    idempotency_key: str = Header(min_length=8, max_length=100),
    ctx: Context = Depends(get_context),
) -> dict:
    if not ctx.is_single_store:
        raise AppError(400, "single_store_required", "Please select one store before billing")
    with ctx.db() as conn:
        return create_bill(conn, ctx, body, idempotency_key)


@router.get("/orders")
def list_orders(
    date: date | None = None,
    account_id: int | None = None,
    payment_mode: PaymentMode | None = None,
    status: Literal["confirmed", "cancelled"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    ctx: Context = Depends(get_context),
) -> dict:
    params = {"date": date, "account": account_id, "mode": payment_mode, "status": status, **visibility(ctx)}
    where = (
        f"WHERE {BILL_VISIBLE} AND (CAST(:date AS date) IS NULL OR o.order_date = :date) "
        "AND (CAST(:account AS bigint) IS NULL OR o.account_id = :account) "
        "AND (CAST(:mode AS text) IS NULL OR o.payment_mode = :mode) "
        "AND (CAST(:status AS text) IS NULL OR o.status = :status)"
    )
    with ctx.db() as conn:
        total = scalar(conn, f"SELECT count(*) FROM sales_orders o {where}", **params)
        orders = rows(
            conn,
            "SELECT o.id, o.bill_no, o.store_id, s.name AS store_name, o.order_date, o.created_at, o.status, "
            "o.payment_mode, o.total_amount, a.customer_name, u.name AS created_by_name, "
            "(SELECT count(*) FROM order_items i WHERE i.order_id = o.id) AS item_count "
            "FROM sales_orders o JOIN stores s ON s.id = o.store_id JOIN users u ON u.id = o.created_by "
            f"LEFT JOIN accounts a ON a.id = o.account_id {where} "
            "ORDER BY o.created_at DESC, o.id DESC LIMIT :limit OFFSET :offset",
            limit=page_size,
            offset=(page - 1) * page_size,
            **params,
        )
    return {"items": orders, "total": total, "page": page, "page_size": page_size}


@router.get("/orders/{order_id}")
def read_order(order_id: int, ctx: Context = Depends(get_context)) -> dict:
    with ctx.db() as conn:
        return get_bill(conn, ctx, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: int, body: CancelIn, ctx: Context = Depends(require_manager)) -> dict:
    with ctx.db() as conn:
        return cancel_bill(conn, ctx, order_id, body.reason)
