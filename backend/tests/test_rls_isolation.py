"""Organization and store isolation, checked at the database and through the API."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import ai_scoped, app_engine, rows, scalar, scoped

ORG_TABLES = ["stores", "users", "categories", "products", "accounts"]
STORE_TABLES = [
    "pricebooks",
    "pricebook_items",
    "locations",
    "inventory",
    "inventory_movements",
    "sales_orders",
    "order_items",
]
VISIBLE_STORES = {
    "owner@sharma.test": {"liquor", "snacks", "dairy"},
    "admin.dairy@sharma.test": {"dairy"},
    "admin.multi@sharma.test": {"snacks", "liquor"},
    "staff.snacks@sharma.test": {"snacks"},
    "staff.liquor@sharma.test": {"liquor"},
    "owner@gupta.test": {"general"},
}


@pytest.mark.parametrize("email", VISIBLE_STORES)
def test_every_table_is_limited_to_org_and_allowed_stores(context, store_ids, email):
    ctx = context(email)
    expected = {store_ids[kind] for kind in VISIBLE_STORES[email]}
    with ctx.db() as conn:
        for table in ORG_TABLES + STORE_TABLES:
            orgs = {r["org_id"] for r in rows(conn, f"SELECT DISTINCT org_id FROM {table}")}
            assert orgs == {ctx.org_id}, table
        for table in [*STORE_TABLES, "bill_counters"]:
            stores = {r["store_id"] for r in rows(conn, f"SELECT DISTINCT store_id FROM {table}")}
            assert stores == expected, table
    with ai_scoped(ctx.scope) as conn:
        for table in [*STORE_TABLES, "store_stock"]:
            stores = {r["store_id"] for r in rows(conn, f"SELECT DISTINCT store_id FROM {table}")}
            assert stores == expected, table


def test_cross_org_sql_returns_nothing(context, store_ids):
    ctx = context("owner@sharma.test")
    other = store_ids["general"]
    with ctx.db() as conn:
        assert scalar(conn, "SELECT count(*) FROM sales_orders WHERE store_id = :s", s=other) == 0
        assert scalar(conn, "SELECT count(*) FROM products WHERE org_id <> :o", o=ctx.org_id) == 0
    # Even a scope that names the other org's store gives nothing, because org_id does not match.
    with ai_scoped(ctx.scope.with_stores([other])) as conn:
        assert scalar(conn, "SELECT count(*) FROM sales_orders") == 0
        assert scalar(conn, "SELECT count(*) FROM stores") == 0


def test_no_scope_means_no_rows(database):
    with app_engine().connect() as conn:
        for table in ORG_TABLES + STORE_TABLES + ["bill_counters", "ai_chat_logs", "user_store_access"]:
            assert scalar(conn, f"SELECT count(*) FROM {table}") == 0, table


def test_cannot_write_into_another_scope(context, store_ids):
    ctx = context("admin.dairy@sharma.test")
    insert = "INSERT INTO locations (org_id, store_id, name) VALUES (:org, :store, 'x')"
    for org, store in [(ctx.org_id, store_ids["snacks"]), (2, store_ids["general"])]:
        with pytest.raises(DBAPIError), ctx.db() as conn:
            conn.execute(text(insert), {"org": org, "store": store})


def test_foreign_keys_cannot_point_at_another_org(context, store_ids, superuser):
    """Postgres FK checks ignore RLS, so the composite keys have to stop this."""
    ctx = context("owner@sharma.test", store_ids["dairy"])
    foreign = superuser.execute("SELECT min(id) FROM products WHERE org_id = 2").fetchone()[0]
    book = superuser.execute("SELECT min(id) FROM pricebooks WHERE store_id = %s", (store_ids["dairy"],))
    with pytest.raises(DBAPIError), ctx.db() as conn:
        conn.execute(
            text(
                "INSERT INTO pricebook_items (org_id, store_id, pricebook_id, product_id, price) "
                "VALUES (:o, :s, :b, :p, 1)"
            ),
            {"o": ctx.org_id, "s": store_ids["dairy"], "b": book.fetchone()[0], "p": foreign},
        )


@pytest.mark.parametrize(
    "query",
    [
        "SELECT set_config('app.org_id', '2', true)",
        "INSERT INTO categories (name) VALUES ('x')",
        "UPDATE products SET name = 'x'",
        "DELETE FROM products",
        "CREATE TABLE t (id int)",
        "SELECT password_hash FROM public.users",
        "SELECT * FROM public.ai_chat_logs",
        "SELECT * FROM public.user_store_access",
        "SELECT * FROM public.organizations",
        "SELECT auth_user_by_email('owner@gupta.test')",
    ],
)
@pytest.mark.parametrize("email", ["owner@sharma.test", "staff.snacks@sharma.test"])
def test_ai_role_cannot_escape_even_without_the_guard(context, email, query):
    with pytest.raises(DBAPIError), ai_scoped(context(email).scope) as conn:
        conn.execute(text(query))


@pytest.mark.parametrize(
    "query",
    [
        "SELECT cost_price FROM public.products",
        "SELECT balance FROM public.accounts",
        "SELECT unit_price FROM public.order_items",
        "SELECT total_amount FROM public.sales_orders",
        "SELECT email FROM public.users",
        "SELECT * FROM ai_admin.products",
    ],
)
def test_staff_ai_role_cannot_read_money_columns_from_raw_tables(context, query):
    with pytest.raises(DBAPIError), ai_scoped(context("staff.snacks@sharma.test").scope) as conn:
        conn.execute(text(query))


def test_staff_ai_sees_old_bills_only_as_quantities(context):
    ctx = context("staff.snacks@sharma.test")
    today = ctx.scope.settings()["app.today"]
    others = "FROM sales_orders WHERE created_by <> :me AND order_date"
    with ai_scoped(ctx.scope) as conn:
        hidden = scalar(conn, f"SELECT count(bill_no) + count(account_id) {others} < :d", me=ctx.user_id, d=today)
        total = scalar(conn, f"SELECT count(*) {others} < :d", me=ctx.user_id, d=today)
        own = scalar(conn, "SELECT count(*) FROM sales_orders WHERE created_by = :m AND bill_no IS NULL", m=ctx.user_id)
    assert hidden == 0 and total > 0 and own == 0


def test_store_header_is_validated(login, store_ids):
    for store in ("snacks", "liquor", "general"):
        assert login("admin.dairy@sharma.test", store_ids[store]).get("/inventory").status_code == 403
    assert login("admin.dairy@sharma.test", 999999).get("/inventory").status_code == 403
    assert login("admin.dairy@sharma.test", "1 OR 1=1").get("/inventory").status_code == 400


def test_api_lists_are_scoped(login, store_ids):
    dairy = login("admin.dairy@sharma.test").get("/inventory").json()
    assert {r["store_id"] for r in dairy} == {store_ids["dairy"]}
    multi = login("admin.multi@sharma.test").get("/inventory").json()
    assert {r["store_id"] for r in multi} == {store_ids["snacks"], store_ids["liquor"]}
    owner = login("owner@sharma.test", store_ids["dairy"]).get("/inventory").json()
    assert {r["store_id"] for r in owner} == {store_ids["dairy"]}


def test_owner_sees_a_new_store_without_setup(login, superuser):
    owner = login("owner@sharma.test")
    body = {"name": "Sharma Express", "store_type": "general", "city": "Pune"}
    created = owner.post("/stores", body)
    assert created.status_code == 201
    store_id = created.json()["id"]
    try:
        assert store_id in [s["id"] for s in owner.get("/stores").json()]
        assert store_id in [s["id"] for s in owner.get("/auth/me").json()["stores"]]
        assert len(login("owner@sharma.test", store_id).get("/pricebooks").json()) == 3
        assert store_id not in [s["id"] for s in login("admin.multi@sharma.test").get("/stores").json()]
    finally:
        for table in ("bill_counters", "locations", "pricebooks"):
            superuser.execute(f"DELETE FROM {table} WHERE store_id = %s", (store_id,))
        superuser.execute("DELETE FROM stores WHERE id = %s", (store_id,))


def test_scope_does_not_leak_between_pooled_connections(context):
    with scoped(context("owner@sharma.test").scope) as conn:
        assert scalar(conn, "SELECT count(*) FROM products") > 0
    with app_engine().connect() as conn:
        assert scalar(conn, "SELECT count(*) FROM products") == 0


def test_ai_customers_by_role(context, superuser):
    """Owner and admin see every customer of the business with the store. Staff see those of their own stores."""
    total, with_store = superuser.execute(
        "SELECT count(*), count(home_store_id) FROM accounts WHERE org_id = 1"
    ).fetchone()
    for email in ("owner@sharma.test", "admin.dairy@sharma.test"):
        with ai_scoped(context(email).scope) as conn:
            assert scalar(conn, "SELECT count(*) FROM accounts") == total
            assert scalar(conn, "SELECT count(home_store) FROM accounts") == with_store
            assert scalar(conn, "SELECT count(DISTINCT home_store) FROM accounts") == 3
    with ai_scoped(context("staff.snacks@sharma.test").scope) as conn:
        assert {r["home_store"] for r in rows(conn, "SELECT home_store FROM accounts")} == {"Sharma Snacks Corner"}
        # Also without the view.
        assert 0 < scalar(conn, "SELECT count(id) FROM public.accounts") < total
    foreign = superuser.execute("SELECT min(id) FROM stores WHERE org_id = 2").fetchone()[0]
    with ai_scoped(context("owner@sharma.test").scope) as conn:
        assert scalar(conn, "SELECT public.home_store_name(:s)", s=foreign) is None
