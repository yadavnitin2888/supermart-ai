"""Counter billing: prices, stock, udhaar, idempotency, numbering and permissions."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

OWNER = "owner@sharma.test"
DAIRY = "admin.dairy@sharma.test"
SNACKS = "staff.snacks@sharma.test"


@pytest.fixture
def db(superuser, store_ids):
    class Db:
        def one(self, query: str, *params):
            return superuser.execute(query, params).fetchone()[0]

        def product(self, name: str) -> int:
            return self.one("SELECT id FROM products WHERE org_id = 1 AND name = %s", name)

        def account(self, name: str) -> int:
            return self.one("SELECT id FROM accounts WHERE org_id = 1 AND customer_name = %s", name)

        def balance(self, account_id: int):
            return self.one("SELECT balance FROM accounts WHERE id = %s", account_id)

        def price(self, store: str, book: str, product_id: int):
            return self.one(
                "SELECT i.price FROM pricebook_items i JOIN pricebooks b ON b.id = i.pricebook_id "
                "WHERE b.store_id = %s AND b.name = %s AND i.product_id = %s",
                store_ids[store],
                book,
                product_id,
            )

        def stock(self, store: str, product_id: int) -> dict[str, int]:
            found = superuser.execute(
                "SELECT l.name, i.quantity FROM inventory i JOIN locations l ON l.id = i.location_id "
                "WHERE i.store_id = %s AND i.product_id = %s",
                (store_ids[store], product_id),
            )
            return dict(found.fetchall())

        def snapshot(self) -> tuple:
            """Changes when anything billing-related is written."""
            return superuser.execute(
                "SELECT (SELECT count(*) FROM sales_orders), (SELECT count(*) FROM order_items), "
                "(SELECT count(*) FROM inventory_movements), (SELECT sum(quantity) FROM inventory), "
                "(SELECT sum(balance) FROM accounts), (SELECT count(*) FROM accounts), "
                "(SELECT sum(last_no) FROM bill_counters)"
            ).fetchone()

    return Db()


def test_bill_takes_stock_from_the_sale_location_only(login, db, store_ids):
    milk = db.product("Amul Taaza Milk 1L")
    before = db.stock("dairy", milk)
    response = login(DAIRY, store_ids["dairy"]).bill({milk: 3})
    assert response.status_code == 201
    bill = response.json()
    assert bill["bill_no"].startswith("DAI-") and bill["customer_name"] is None
    after = db.stock("dairy", milk)
    assert after == {"Chiller": before["Chiller"] - 3, "Back room": before["Back room"]}
    movement = db.one(
        "SELECT change_qty FROM inventory_movements WHERE note = %s AND reason = 'sale'",
        f"Bill {bill['bill_no']}",
    )
    assert movement == -3


def test_price_comes_from_the_right_pricebook(login, db, store_ids):
    milk = db.product("Amul Cow Milk 500ml")
    api = login(DAIRY, store_ids["dairy"])
    standard, wholesale = (db.price("dairy", book, milk) for book in ("Standard", "Wholesale"))
    assert wholesale < standard

    body = {
        "payment_mode": "cash",
        "total_amount": 1,
        "items": [{"product_id": milk, "quantity": 2, "unit_price": 1, "price": 1}],
    }
    cheating = api.post("/sales/orders", body, **{"Idempotency-Key": uuid.uuid4().hex}).json()
    assert cheating["total_amount"] == 2 * standard

    hotel = api.bill({milk: 2}, account_id=db.account("Hotel Shivneri")).json()
    assert hotel["total_amount"] == 2 * wholesale and hotel["pricebook"] == "Wholesale"

    retail_book = db.one("SELECT id FROM pricebooks WHERE store_id = %s AND name = 'Retail'", store_ids["dairy"])
    chosen = api.bill({milk: 1}, pricebook_id=retail_book).json()
    assert chosen["total_amount"] == db.price("dairy", "Retail", milk)


def test_staff_cannot_choose_a_pricebook(login, db, store_ids):
    book = db.one("SELECT id FROM pricebooks WHERE store_id = %s AND name = 'Wholesale'", store_ids["snacks"])
    response = login(SNACKS, store_ids["snacks"]).bill({db.product("Parle-G 250g"): 1}, pricebook_id=book)
    assert response.status_code == 403


def test_not_enough_stock_writes_nothing(login, db, store_ids):
    gold, taaza = db.product("Amul Gold Milk 500ml"), db.product("Amul Taaza Milk 1L")
    before = db.snapshot()
    response = login(DAIRY, store_ids["dairy"]).bill({taaza: 1, gold: 50})
    assert response.status_code == 409
    error = response.json()["error"]
    assert "Amul Gold Milk 500ml" in error["message"] and "2" in error["message"]
    assert [line["product_id"] for line in error["lines"]] == [gold]
    assert db.snapshot() == before


def test_product_without_a_price_is_rejected(login, db, store_ids):
    before = db.snapshot()
    response = login(DAIRY, store_ids["dairy"]).bill({db.product("Old Monk Rum 750ml"): 1})
    assert response.status_code == 400 and response.json()["error"]["code"] == "no_price"
    assert db.snapshot() == before


def test_credit_needs_an_active_customer(login, db, store_ids):
    api = login(DAIRY, store_ids["dairy"])
    milk, blocked = db.product("Amul Taaza Milk 1L"), db.account("Ashok Londhe")
    before = db.snapshot()
    for extra in ({}, {"account_id": blocked}):
        response = api.bill({milk: 1}, "credit", **extra)
        assert response.status_code == 400 and response.json()["error"]["code"] == "credit_not_allowed"
    assert db.snapshot() == before
    assert api.bill({milk: 1}, "upi", account_id=blocked).status_code == 201


def test_credit_bill_and_cancel_round_trip(login, db, store_ids):
    api = login(DAIRY, store_ids["dairy"])
    milk, customer = db.product("Amul Taaza Milk 1L"), db.account("Sunita Deshmukh")
    balance, stock = db.balance(customer), db.stock("dairy", milk)

    bill = api.bill({milk: 2}, "credit", account_id=customer).json()
    assert db.balance(customer) == balance + int(bill["total_amount"])

    for _ in range(2):  # the second cancel changes nothing
        cancelled = api.post(f"/sales/orders/{bill['id']}/cancel", {"reason": "test"})
        assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
        assert db.balance(customer) == balance
        assert db.stock("dairy", milk) == stock
    returns = "SELECT count(*) FROM inventory_movements WHERE reason = 'return' AND note = %s"
    assert db.one(returns, f"Cancelled {bill['bill_no']}") == 1


def test_same_idempotency_key_makes_one_bill(login, db, store_ids):
    api = login(DAIRY, store_ids["dairy"])
    milk, key = db.product("Amul Taaza Milk 1L"), uuid.uuid4().hex
    with ThreadPoolExecutor(5) as pool:
        bills = [r.json() for r in pool.map(lambda _: api.bill({milk: 1}, key=key), range(5))]
    assert len({b["id"] for b in bills}) == 1
    assert db.one("SELECT count(*) FROM sales_orders WHERE idempotency_key = %s", key) == 1


def test_bill_numbers_are_sequential_under_load(login, db, store_ids):
    api = login(SNACKS, store_ids["snacks"])
    soda = db.product("Kinley Water 1L")
    last = db.one("SELECT last_no FROM bill_counters WHERE store_id = %s", store_ids["snacks"])
    stock = db.stock("snacks", soda)["Main shelf"]
    assert stock >= 20
    with ThreadPoolExecutor(20) as pool:
        responses = list(pool.map(lambda _: api.bill({soda: 1}), range(20)))
    assert {r.status_code for r in responses} == {201}
    numbers = sorted(r.json()["bill_no"] for r in responses)
    assert numbers == [f"SNA-{n:06d}" for n in range(last + 1, last + 21)]
    assert db.stock("snacks", soda)["Main shelf"] == stock - 20


def test_store_and_role_limits(login, db, store_ids):
    milk = db.product("Amul Taaza Milk 1L")
    for email in (OWNER, SNACKS):  # 'all' is refused even for a user with one store
        assert login(email, "all").bill({milk: 1}).status_code == 400
    assert login(SNACKS, store_ids["dairy"]).bill({milk: 1}).status_code == 403
    staff = login(SNACKS, store_ids["snacks"])
    bill = staff.bill({db.product("Parle-G 250g"): 1}).json()
    assert staff.post(f"/sales/orders/{bill['id']}/cancel", {"reason": "x"}).status_code == 403
    other_store = login(DAIRY, store_ids["dairy"])
    assert other_store.post(f"/sales/orders/{bill['id']}/cancel", {"reason": "x"}).status_code == 404


def test_new_customer_is_created_once(login, db, store_ids):
    api = login(SNACKS, store_ids["snacks"])
    biscuit = db.product("Parle-G 250g")
    new = {"name": "Naya Grahak", "phone": "98111 22233"}
    first = api.bill({biscuit: 1}, "credit", new_customer=new).json()
    again = api.bill({biscuit: 1}, new_customer=new | {"name": "Other Name"}).json()
    assert first["account_id"] == again["account_id"] and again["customer_name"] == "Naya Grahak"
    home = db.one("SELECT home_store_id FROM accounts WHERE id = %s", first["account_id"])
    assert home == store_ids["snacks"] and db.balance(first["account_id"]) == int(first["total_amount"])


def test_staff_see_own_bills_and_todays_bills(login, db, store_ids):
    staff = login(SNACKS, store_ids["snacks"])
    me = staff.get("/auth/me").json()["id"]
    visible = staff.get("/sales/orders", page_size=1).json()["total"]
    expected = db.one(
        "SELECT count(*) FROM sales_orders WHERE store_id = %s AND (created_by = %s OR order_date = '2026-12-07')",
        store_ids["snacks"],
        me,
    )
    assert visible == expected
    old = db.one(
        "SELECT min(id) FROM sales_orders WHERE store_id = %s AND created_by <> %s AND order_date < '2026-12-01'",
        store_ids["snacks"],
        me,
    )
    assert staff.get(f"/sales/orders/{old}").status_code == 404
    assert login(OWNER).get(f"/sales/orders/{old}").status_code == 200


def test_counter_search(login, db, store_ids):
    api = login(SNACKS, store_ids["snacks"])
    coke = api.get("/billing/products", q="coke 500").json()
    assert [p["name"] for p in coke] == ["Coca-Cola 500ml"]
    assert coke[0]["stock"] == db.stock("snacks", coke[0]["id"])["Main shelf"]  # sale location only
    assert api.get("/billing/products", q=coke[0]["sku"]).json()[0]["id"] == coke[0]["id"]
    assert api.get("/billing/products", q="old monk").json() == []  # not sold in this store
    wholesale = api.get("/billing/products", ids=[coke[0]["id"]], account_id=db.account("Sai Canteen")).json()
    assert wholesale[0]["price"] < coke[0]["price"]
    assert login(OWNER, "all").get("/billing/products", q="coke").status_code == 400
