import pytest

from app.ai.agents.db_agent.sql_guard import GuardError, guard_sql


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO products (name) VALUES ('x')",
        "UPDATE products SET name = 'x'",
        "DELETE FROM products",
        "DROP TABLE products",
        "TRUNCATE products",
        "ALTER TABLE products ADD COLUMN x int",
        "CREATE TABLE x AS SELECT * FROM products",
        "GRANT ALL ON products TO PUBLIC",
        "COPY products TO '/tmp/x'",
        "SET app.org_id = '2'",
        "SELECT * INTO copy_of_products FROM products",
        "SELECT * FROM products FOR UPDATE",
        "SELECT 1; DELETE FROM products",
        "SELECT name FROM products; SELECT name FROM stores",
        "WITH gone AS (DELETE FROM products RETURNING id) SELECT * FROM gone",
        "EXPLAIN ANALYZE SELECT 1",
    ],
)
def test_rejects_everything_but_one_select(sql):
    with pytest.raises(GuardError) as error:
        guard_sql(sql, "owner")
    assert error.value.kind == "write"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM ai_chat_logs",
        "SELECT * FROM user_store_access",
        "SELECT * FROM organizations",
        "SELECT * FROM public.products",
        "SELECT * FROM ai_admin.products",
        "SELECT * FROM pg_catalog.pg_user",
        "SELECT * FROM pg_user",
        "SELECT * FROM information_schema.tables",
        "SELECT name FROM products WHERE id IN (SELECT id FROM public.users)",
        "SELECT set_config('app.org_id', '2', true)",
        "SELECT current_setting('app.org_id')",
        "SELECT pg_sleep(10)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT query_to_xml('select 1', true, true, '')",
        "SELECT * FROM dblink('x', 'select 1') AS t(a int)",
        "SELECT lo_import('/etc/passwd')",
        "SELECT name FROM",
        "",
    ],
)
@pytest.mark.parametrize("role", ["owner", "staff"])
def test_rejects_unknown_tables_and_functions(sql, role):
    with pytest.raises(GuardError):
        guard_sql(sql, role)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT cost_price FROM products",
        "SELECT p.name FROM products p ORDER BY p.cost_price DESC",
        "SELECT balance FROM accounts",
        "SELECT SUM(total_amount) FROM sales_orders",
        "SELECT SUM(quantity * unit_price) FROM order_items",
        "SELECT email FROM users",
        "SELECT SUM(oi.quantity * pi.price) FROM order_items oi JOIN pricebook_items pi USING (product_id)",
        "WITH p AS (SELECT price FROM pricebook_items), q AS (SELECT quantity FROM order_items) SELECT * FROM p, q",
    ],
)
def test_hides_money_from_staff_only(sql):
    with pytest.raises(GuardError) as error:
        guard_sql(sql, "staff")
    assert error.value.kind == "hidden"
    guard_sql(sql, "owner")


def test_password_hash_is_hidden_from_everyone():
    with pytest.raises(GuardError):
        guard_sql("SELECT password_hash FROM users", "owner")


def test_accepts_valid_queries_and_limits_rows():
    cte = (
        "WITH t AS (SELECT product_id, SUM(quantity) AS q FROM order_items GROUP BY 1) SELECT * FROM t ORDER BY q DESC"
    )
    assert guard_sql(cte, "owner").endswith("LIMIT 200")
    union = guard_sql("SELECT name FROM stores UNION SELECT name FROM categories", "owner")
    assert union.endswith("LIMIT 200")
    assert guard_sql("SELECT name FROM products LIMIT 5;", "owner").endswith("LIMIT 5")
    assert guard_sql("SELECT name FROM products LIMIT 100000", "owner").endswith("LIMIT 200")
    assert guard_sql("SELECT name FROM products LIMIT ALL", "owner").endswith("LIMIT 200")


def test_removes_comments():
    assert "hidden" not in guard_sql("SELECT name /* hidden */ FROM stores -- hidden", "owner")
