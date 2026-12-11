"""Proves the assistant reads live data: make a bill through the API, then ask about it.

python -m pytest evals/test_billing_then_ask.py
"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from evals.run_eval import EVAL_DB, get_settings, llm, seed

PRODUCT, CUSTOMER = "Amul Taaza Milk 1L", "Geeta Sawant"
pytestmark = pytest.mark.skipif(not llm.is_configured(), reason="no LLM key in .env")


def numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


@pytest.fixture(scope="module")
def db():
    llm.max_retries = 8
    seed.create_database(EVAL_DB)
    seed.seed(get_settings().seed_today, quiet=True)
    with seed.connect() as conn:
        conn.autocommit = True
        yield conn


def test_answers_include_the_new_bill(db):
    def sold_today() -> int:
        return db.execute(
            "SELECT COALESCE(sum(i.quantity), 0) FROM order_items i JOIN sales_orders o ON o.id = i.order_id "
            "JOIN products p ON p.id = i.product_id JOIN stores s ON s.id = o.store_id "
            "WHERE p.name = %s AND s.name = 'Sharma Dairy' AND o.status = 'confirmed' AND o.order_date = %s",
            (PRODUCT, get_settings().seed_today),
        ).fetchone()[0]

    store_id = db.execute("SELECT id FROM stores WHERE name = 'Sharma Dairy'").fetchone()[0]
    org = "org_id = (SELECT org_id FROM stores WHERE id = %s)"
    product_id = db.execute(f"SELECT id FROM products WHERE name = %s AND {org}", (PRODUCT, store_id)).fetchone()[0]
    account_id, old_balance = db.execute(
        f"SELECT id, balance FROM accounts WHERE customer_name = %s AND {org}", (CUSTOMER, store_id)
    ).fetchone()
    old_sold = sold_today()

    client = TestClient(app)
    login = client.post("/api/auth/login", json={"email": "admin.dairy@sharma.test", "password": "Admin@123"}).json()
    headers = {"Authorization": f"Bearer {login['access_token']}", "X-Store-Id": str(store_id)}
    bill = client.post(
        "/api/sales/orders",
        headers=headers | {"Idempotency-Key": uuid.uuid4().hex},
        json={
            "account_id": account_id,
            "payment_mode": "credit",
            "items": [{"product_id": product_id, "quantity": 3}],
        },
    )
    assert bill.is_success, bill.text
    new_balance = float(old_balance) + bill.json()["total_amount"]
    assert sold_today() == old_sold + 3

    def ask(question: str) -> str:
        reply = client.post("/api/chat", headers=headers, json={"message": question, "thread_id": uuid.uuid4().hex})
        assert reply.is_success, reply.text
        return reply.json()["answer"]

    answer = ask("aaj Amul Taaza kitna bika?")
    assert old_sold + 3 in numbers(answer), answer
    answer = ask(f"{CUSTOMER} ka udhaar kitna hai?")
    assert new_balance in numbers(answer), answer
