"""Counter billing rules. Each function runs inside the caller's single transaction."""

from decimal import Decimal

from sqlalchemy import Connection, text

from app.auth.context import Context
from app.config import get_settings, now, today
from app.db import row, rows, scalar
from app.errors import AppError, forbidden, not_found
from app.schemas.requests import BillIn

# Staff may open their own bills and today's store bills. Callers pass staff, me and today.
BILL_VISIBLE = "(NOT :staff OR o.created_by = :me OR o.order_date = :today)"


def visibility(ctx: Context) -> dict:
    return {"staff": ctx.is_staff, "me": ctx.user_id, "today": today()}


def choose_pricebook(
    conn: Connection, ctx: Context, store_id: int, pricebook_id: int | None, account_type: str | None
) -> int:
    """Given pricebook (owner/admin) -> Wholesale for wholesale customers -> store default."""
    if pricebook_id is not None:
        if ctx.is_staff:
            raise forbidden("Only an owner or admin can choose a pricebook")
        found = scalar(
            conn,
            "SELECT id FROM pricebooks WHERE id = :id AND store_id = :store",
            id=pricebook_id,
            store=store_id,
        )
        if found is None:
            raise not_found("Pricebook")
        return found
    return scalar(
        conn,
        "SELECT id FROM pricebooks WHERE store_id = :store AND (is_default OR (:wholesale AND name = 'Wholesale')) "
        "ORDER BY (:wholesale AND name = 'Wholesale') DESC LIMIT 1",
        store=store_id,
        wholesale=account_type == "wholesale",
    )


def get_bill(conn: Connection, ctx: Context, order_id: int) -> dict:
    bill = row(
        conn,
        f"""
        SELECT o.id, o.bill_no, o.store_id, s.name AS store_name, s.city AS store_city, o.order_date,
               o.created_at, o.status, o.payment_mode, o.total_amount, o.cancel_reason, o.account_id,
               a.customer_name, a.phone AS customer_phone, u.name AS created_by_name, pb.name AS pricebook
        FROM sales_orders o
        JOIN stores s ON s.id = o.store_id
        JOIN users u ON u.id = o.created_by
        JOIN pricebooks pb ON pb.id = o.pricebook_id
        LEFT JOIN accounts a ON a.id = o.account_id
        WHERE o.id = :id AND {BILL_VISIBLE}
        """,
        id=order_id,
        **visibility(ctx),
    )
    if bill is None:
        raise not_found("Bill")
    bill["items"] = rows(
        conn,
        "SELECT i.product_id, p.name, p.unit_size, i.quantity, i.unit_price, "
        "i.quantity * i.unit_price AS line_total "
        "FROM order_items i JOIN products p ON p.id = i.product_id WHERE i.order_id = :id ORDER BY i.id",
        id=order_id,
    )
    return bill


def _resolve_customer(conn: Connection, ctx: Context, store_id: int, body: BillIn) -> dict | None:
    columns = "SELECT id, customer_name, type, status FROM accounts"
    if body.account_id is not None:
        account = row(conn, f"{columns} WHERE id = :id FOR UPDATE", id=body.account_id)
        if account is None:
            raise not_found("Customer")
        return account
    if body.new_customer is None:
        return None
    phone = body.new_customer.phone
    conn.execute(
        text(
            "INSERT INTO accounts (org_id, home_store_id, customer_name, phone, type, owner_id) "
            "VALUES (:org, :store, :name, :phone, 'retail', :user) ON CONFLICT (org_id, phone) DO NOTHING"
        ),
        {
            "org": ctx.org_id,
            "store": store_id,
            "name": body.new_customer.name,
            "phone": phone,
            "user": ctx.user_id,
        },
    )
    return row(conn, f"{columns} WHERE phone = :phone FOR UPDATE", phone=phone)


def _sale_location(conn: Connection, store_id: int) -> int:
    location = scalar(conn, "SELECT id FROM locations WHERE store_id = :store AND is_sale_location", store=store_id)
    if location is None:
        raise AppError(409, "no_sale_location", "This store has no sale location")
    return location


def _change_stock(
    conn: Connection,
    ctx: Context,
    store_id: int,
    location_id: int,
    changes: dict[int, int],
    reason: str,
    note: str,
) -> None:
    for product_id in sorted(changes):  # fixed order, so two transactions cannot deadlock
        params = {
            "org": ctx.org_id,
            "store": store_id,
            "product": product_id,
            "location": location_id,
            "qty": changes[product_id],
            "reason": reason,
            "note": note,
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
        conn.execute(
            text(
                "INSERT INTO inventory (org_id, store_id, product_id, location_id, quantity, updated_at) "
                "VALUES (:org, :store, :product, :location, :qty, :at) "
                "ON CONFLICT (product_id, location_id) DO UPDATE "
                "SET quantity = inventory.quantity + EXCLUDED.quantity, updated_at = EXCLUDED.updated_at"
            ),
            params,
        )


def _check_lines(
    conn: Connection, pricebook_id: int, location_id: int, quantities: dict[int, int]
) -> dict[int, Decimal]:
    """Return the server-side price per product, or raise with every line that cannot be sold."""
    ids = list(quantities)
    # Lock first: the availability read below must not change before this transaction ends.
    stock = {
        r["product_id"]: r["quantity"]
        for r in rows(
            conn,
            "SELECT product_id, quantity FROM inventory WHERE location_id = :location AND product_id = ANY(:ids) "
            "ORDER BY product_id FOR UPDATE",
            location=location_id,
            ids=ids,
        )
    }
    products = {
        r["id"]: r
        for r in rows(
            conn,
            "SELECT p.id, p.name, i.price FROM products p "
            "LEFT JOIN pricebook_items i ON i.product_id = p.id AND i.pricebook_id = :book "
            "WHERE p.id = ANY(:ids) AND p.is_active",
            book=pricebook_id,
            ids=ids,
        )
    }
    problems = []
    for product_id, quantity in quantities.items():
        product = products.get(product_id)
        available = stock.get(product_id, 0)
        if product is None:
            code, message = "unknown_product", "This product does not exist"
        elif product["price"] is None:
            code, message = "no_price", f"{product['name']} has no price in this pricebook"
        elif available < quantity and not get_settings().allow_negative_stock:
            code = "not_enough_stock"
            message = f"{product['name']}: only {max(available, 0)} available at the counter"
        else:
            continue
        problems.append({"product_id": product_id, "code": code, "message": message})
    if problems:
        first = problems[0]
        status = 409 if all(p["code"] == "not_enough_stock" for p in problems) else 400
        raise AppError(status, first["code"], first["message"], lines=problems)
    return {pid: product["price"] for pid, product in products.items()}


def create_bill(conn: Connection, ctx: Context, body: BillIn, idempotency_key: str) -> dict:
    store_id = ctx.require_single_store()

    # The counter lock makes billing in one store sequential. That gives gap-free numbers and also
    # makes the idempotency check race-free.
    conn.execute(
        text("INSERT INTO bill_counters (store_id) VALUES (:store) ON CONFLICT DO NOTHING"),
        {"store": store_id},
    )
    last_no = scalar(conn, "SELECT last_no FROM bill_counters WHERE store_id = :store FOR UPDATE", store=store_id)
    existing = scalar(
        conn,
        "SELECT id FROM sales_orders WHERE store_id = :store AND idempotency_key = :key",
        store=store_id,
        key=idempotency_key,
    )
    if existing is not None:
        return get_bill(conn, ctx, existing)

    account = _resolve_customer(conn, ctx, store_id, body)
    if body.payment_mode == "credit":
        if account is None:
            raise AppError(400, "credit_not_allowed", "Udhaar needs a customer. Walk-in must pay now")
        if account["status"] != 1:
            raise AppError(400, "credit_not_allowed", f"{account['customer_name']} is blocked and cannot buy on udhaar")

    pricebook_id = choose_pricebook(conn, ctx, store_id, body.pricebook_id, account and account["type"])
    location_id = _sale_location(conn, store_id)
    quantities: dict[int, int] = {}
    for item in body.items:
        quantities[item.product_id] = quantities.get(item.product_id, 0) + item.quantity
    prices = _check_lines(conn, pricebook_id, location_id, quantities)

    number = last_no + 1
    bill_no = f"{scalar(conn, 'SELECT bill_prefix(:store)', store=store_id)}-{number:06d}"
    total = sum((prices[pid] * qty for pid, qty in quantities.items()), Decimal(0))
    conn.execute(
        text("UPDATE bill_counters SET last_no = :number WHERE store_id = :store"),
        {"number": number, "store": store_id},
    )
    order_id = scalar(
        conn,
        "INSERT INTO sales_orders (org_id, store_id, account_id, created_by, pricebook_id, order_date, created_at, "
        "bill_no, payment_mode, total_amount, idempotency_key) "
        "VALUES (:org, :store, :account, :user, :book, :day, :at, :bill_no, :mode, :total, :key) RETURNING id",
        org=ctx.org_id,
        store=store_id,
        account=account and account["id"],
        user=ctx.user_id,
        book=pricebook_id,
        day=today(),
        at=now(),
        bill_no=bill_no,
        mode=body.payment_mode,
        total=total,
        key=idempotency_key,
    )
    conn.execute(
        text(
            "INSERT INTO order_items (org_id, store_id, order_id, product_id, quantity, unit_price) "
            "VALUES (:org, :store, :order, :product, :qty, :price)"
        ),
        [
            {
                "org": ctx.org_id,
                "store": store_id,
                "order": order_id,
                "product": pid,
                "qty": qty,
                "price": prices[pid],
            }
            for pid, qty in quantities.items()
        ],
    )
    changes = {pid: -qty for pid, qty in quantities.items()}
    _change_stock(conn, ctx, store_id, location_id, changes, "sale", f"Bill {bill_no}")
    if account and body.payment_mode == "credit":
        conn.execute(
            text("UPDATE accounts SET balance = balance + :total WHERE id = :id"),
            {"total": total, "id": account["id"]},
        )
    return get_bill(conn, ctx, order_id)


def cancel_bill(conn: Connection, ctx: Context, order_id: int, reason: str) -> dict:
    order = row(
        conn,
        "SELECT id, store_id, bill_no, status, account_id, payment_mode, total_amount "
        "FROM sales_orders WHERE id = :id FOR UPDATE",
        id=order_id,
    )
    if order is None:
        raise not_found("Bill")
    if order["status"] == "confirmed":
        conn.execute(
            text(
                "UPDATE sales_orders SET status = 'cancelled', cancelled_by = :user, cancel_reason = :reason "
                "WHERE id = :id"
            ),
            {"user": ctx.user_id, "reason": reason, "id": order_id},
        )
        items = rows(
            conn,
            "SELECT product_id, sum(quantity)::int AS quantity FROM order_items WHERE order_id = :id GROUP BY 1",
            id=order_id,
        )
        changes = {i["product_id"]: i["quantity"] for i in items}
        location_id = _sale_location(conn, order["store_id"])
        _change_stock(conn, ctx, order["store_id"], location_id, changes, "return", f"Cancelled {order['bill_no']}")
        if order["payment_mode"] == "credit":
            conn.execute(
                text("UPDATE accounts SET balance = balance - :total WHERE id = :id"),
                {"total": order["total_amount"], "id": order["account_id"]},
            )
    return get_bill(conn, ctx, order_id)
