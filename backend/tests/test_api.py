"""Role permissions and the non-billing endpoints."""

import uuid

import pytest

OWNER = "owner@sharma.test"
DAIRY = "admin.dairy@sharma.test"
SNACKS = "staff.snacks@sharma.test"


def product_body(category_id: int) -> dict:
    code = uuid.uuid4().hex[:8]
    return {
        "name": f"Test {code}",
        "sku": code,
        "category_id": category_id,
        "cost_price": 10,
        "reorder_level": 5,
    }


def test_login_and_me(client, login):
    wrong = client.post("/api/auth/login", json={"email": OWNER, "password": "nope"})
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "invalid_login"
    assert client.get("/api/products").status_code == 401
    me = login(OWNER).get("/auth/me").json()
    assert me["role"] == "owner" and len(me["stores"]) == 3
    assert len(login(SNACKS).get("/auth/me").json()["stores"]) == 1


# (role, method, path, allowed). Bodies are invalid on purpose: 403 is decided before anything is written.
@pytest.mark.parametrize(
    ("email", "path", "status"),
    [
        (OWNER, "/sales/summary", 200),
        (DAIRY, "/sales/summary", 200),
        (SNACKS, "/sales/summary", 403),
        (OWNER, "/users", 200),
        (DAIRY, "/users", 403),
        (SNACKS, "/users", 403),
        (SNACKS, "/products", 200),
        (SNACKS, "/pricebooks", 200),
        (SNACKS, "/inventory", 200),
        (SNACKS, "/accounts", 200),
    ],
)
def test_read_permissions(login, email, path, status):
    assert login(email).get(path).status_code == status


def test_write_permissions(login, store_ids):
    staff = login(SNACKS, store_ids["snacks"])
    admin = login(DAIRY, store_ids["dairy"])
    category = staff.get("/categories").json()[0]["id"]
    store = {"name": "X", "store_type": "other", "city": "Pune"}
    user = {"name": "X", "email": "x@x.test", "password": "longenough", "role": "staff"}
    account = {"customer_name": "X", "phone": "9000000001"}
    book = staff.get("/pricebooks").json()[0]["id"]

    assert staff.post("/products", product_body(category)).status_code == 403
    assert staff.put("/products/1", product_body(category)).status_code == 403
    assert staff.delete("/products/1").status_code == 403
    assert staff.put(f"/pricebooks/{book}/items/1", {"price": 1}).status_code == 403
    assert staff.post("/accounts", account).status_code == 403
    for api in (staff, admin):
        assert api.post("/stores", store).status_code == 403
        assert api.put(f"/stores/{store_ids['dairy']}", store).status_code == 403
        assert api.post("/users", user).status_code == 403
        assert api.put("/users/2/stores", {"store_ids": []}).status_code == 403


def test_cost_price_is_hidden_from_staff(login):
    staff, admin = login(SNACKS), login(DAIRY)
    assert all("cost_price" not in p for p in staff.get("/products").json())
    assert all("cost_price" in p for p in admin.get("/products").json())
    for api, visible in ((staff, False), (admin, True)):
        book = api.get("/pricebooks").json()[0]["id"]
        item = api.get(f"/pricebooks/{book}/items").json()[0]
        assert ("cost_price" in item, "margin" in item) == (visible, visible)


def test_product_crud(login):
    api = login(DAIRY)
    category = api.get("/categories").json()[0]["id"]
    body = product_body(category)
    created = api.post("/products", body)
    assert created.status_code == 201
    product_id = created.json()["id"]
    assert api.post("/products", body).json()["error"]["code"] == "duplicate"
    updated = api.put(f"/products/{product_id}", body | {"brand": "Changed"})
    assert updated.json()["brand"] == "Changed"
    assert api.delete(f"/products/{product_id}").status_code == 204
    assert api.delete(f"/products/{product_id}").status_code == 404
    assert api.get("/products", q=body["sku"]).json() == []


def test_price_edit_needs_one_allowed_store(login, store_ids):
    owner_all, owner = login(OWNER), login(OWNER, store_ids["dairy"])
    book = owner.get("/pricebooks").json()[0]["id"]
    item = owner.get(f"/pricebooks/{book}/items").json()[0]
    path = f"/pricebooks/{book}/items/{item['product_id']}"
    assert owner_all.put(path, {"price": 5}).status_code == 400
    assert login("admin.multi@sharma.test", store_ids["snacks"]).put(path, {"price": 5}).status_code == 404
    assert owner.put(path, {"price": 0}).status_code == 422
    assert owner.put(path, {"price": item["price"] + 1}).json()["price"] == item["price"] + 1
    owner.put(path, {"price": item["price"]})


def test_stock_movement_updates_inventory_and_history(login, store_ids):
    api = login(SNACKS, store_ids["snacks"])
    stock = next(r for r in api.get("/inventory").json() if r["name"] == "Perk 22g")
    location = stock["locations"][1]
    body = {"product_id": stock["product_id"], "location_id": location["location_id"], "quantity": 7}

    added = api.post("/inventory/movements", body | {"reason": "purchase", "note": "test"})
    assert added.status_code == 201 and added.json()["quantity"] == location["quantity"] + 7
    last = api.get("/inventory/movements", product_id=stock["product_id"]).json()[0]
    assert (last["change_qty"], last["reason"], last["note"]) == (7, "purchase", "test")

    removed = api.post("/inventory/movements", body | {"reason": "damage"})
    assert removed.json()["quantity"] == location["quantity"]
    too_much = api.post("/inventory/movements", body | {"reason": "damage", "quantity": 99999})
    assert too_much.status_code == 409
    assert login(OWNER).post("/inventory/movements", body | {"reason": "purchase"}).status_code == 400
    other = login("staff.liquor@sharma.test", store_ids["liquor"])
    assert other.post("/inventory/movements", body | {"reason": "purchase"}).status_code == 404


def test_low_stock_edge_cases(login, store_ids):
    low = login(OWNER).get("/inventory", low_stock=True).json()
    names = {(r["store_id"], r["name"]) for r in low}
    dairy, snacks, liquor = store_ids["dairy"], store_ids["snacks"], store_ids["liquor"]
    assert (dairy, "Britannia Cheese Cubes 200g") in names  # no inventory row
    assert (snacks, "Maggi Noodles 70g") in names  # high stock, higher reorder level
    assert (snacks, "Haldiram Bhujia 200g") not in names  # low on one shelf, fine in total
    assert (liquor, "Coca-Cola 500ml") in names and (snacks, "Coca-Cola 500ml") not in names
    assert not any(r["store_id"] == liquor and "Milk" in r["name"] for r in low)


def test_sales_summary(login, superuser, store_ids):
    everything = login(OWNER).get("/sales/summary", days=30).json()
    assert [s["store_name"] for s in everything["by_store"]][0] == "Sharma Dairy"
    assert everything["revenue"] == pytest.approx(sum(s["revenue"] for s in everything["by_store"]))
    assert len(everything["by_day"]) == 30 and len(everything["top_products"]) == 5
    assert everything["today"]["orders"] > 0
    one = login(OWNER, store_ids["dairy"]).get("/sales/summary").json()
    assert one["by_store"] == [] and one["revenue"] < everything["revenue"]
    top = {p["name"] for p in everything["top_products"]}
    assert "Amul Cheese Slices 200g" not in top  # cancelled and old orders must not count


def test_owner_manages_users_and_stores(login, client):
    owner = login(OWNER)
    email = f"new.{uuid.uuid4().hex[:6]}@sharma.test"
    stores = [s["id"] for s in owner.get("/stores").json()]
    body = {
        "name": "New Person",
        "email": email,
        "password": "Staff@123",
        "role": "staff",
        "store_ids": stores[:1],
    }
    created = owner.post("/users", body)
    assert created.status_code == 201
    token = client.post("/api/auth/login", json={"email": email, "password": "Staff@123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert [s["id"] for s in client.get("/api/stores", headers=headers).json()] == stores[:1]
    assert owner.put(f"/users/{created.json()['id']}/stores", {"store_ids": stores[1:]}).status_code == 200
    assert [s["id"] for s in client.get("/api/stores", headers=headers).json()] == stores[1:]
    assert owner.put(f"/users/{created.json()['id']}/stores", {"store_ids": [4]}).status_code == 400


def test_accounts(login):
    api = login(DAIRY)
    body = {"customer_name": "Test Customer", "phone": "+91 90000 12345", "type": "wholesale"}
    created = api.post("/accounts", body)
    assert created.status_code == 201 and created.json()["phone"] == "9000012345"
    assert api.post("/accounts", body).status_code == 409
    account_id = created.json()["id"]
    blocked = api.put(f"/accounts/{account_id}", body | {"status": 2})
    assert blocked.json()["status"] == 2
    assert account_id in [a["id"] for a in api.get("/accounts", status="2").json()]
    assert api.get("/accounts/lookup", phone="9000012345").json()["id"] == account_id
    assert api.get("/accounts/lookup", phone="9111111111").status_code == 404
