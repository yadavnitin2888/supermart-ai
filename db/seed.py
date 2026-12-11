"""Deterministic seed data.

python db/seed.py --reset           recreate the schema, then seed with SEED_TODAY
python db/seed.py --reset --demo    same, but "today" is the real date
python db/seed.py                   truncate and seed again (schema unchanged)
python db/seed.py --migrate         only apply billing + security to an existing database
"""

import argparse
import random
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from psycopg import sql

DB_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(DB_DIR), str(DB_DIR.parent / "backend")]

from seed_data import (  # noqa: E402
    AGE_RESTRICTED,
    CATEGORIES,
    EXPENSIVE_PRODUCT,
    NEW_PRODUCT,
    ORGS,
    STOCK_OVERRIDES,
    TRAP_PRODUCTS,
    OrgSpec,
    StoreSpec,
)

from app.auth.passwords import hash_password  # noqa: E402
from app.config import get_settings  # noqa: E402

DAYS = 120
MORNING_BILLS = 6  # orders per store dated "today", so a demo never starts empty


def pricebook_prices(standard: int) -> dict[str, int]:
    return {
        "Standard": standard,
        "Wholesale": min(standard - 1, round(standard * 0.92)),
        "Retail": max(standard + 1, round(standard * 1.08)),
    }


class Seeder:
    def __init__(self, conn: psycopg.Connection, today: date, not_after: datetime | None):
        self.conn = conn
        self.today = today
        self.not_after = not_after
        self.start = today - timedelta(days=DAYS)
        self.tz = ZoneInfo(get_settings().app_timezone)
        self.rng = random.Random(42)
        self.summary: list[str] = []

    def at(self, day: date, minutes: int) -> datetime:
        return datetime.combine(day, time(0), self.tz) + timedelta(minutes=minutes)

    def insert(self, table: str, **values: object) -> int:
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, values)),
            sql.SQL(", ").join([sql.Placeholder()] * len(values)),
        )
        return self.conn.execute(query, list(values.values())).fetchone()[0]

    def copy(self, table: str, columns: str, rows: list[tuple]) -> None:
        query = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns.split()))
        )
        with self.conn.cursor() as cur, cur.copy(query) as copy:
            for row in rows:
                copy.write_row(row)

    def run(self) -> None:
        self.conn.execute(
            "TRUNCATE ai_chat_logs, bill_counters, order_items, sales_orders, inventory_movements, "
            "inventory, locations, pricebook_items, user_store_access, pricebooks, accounts, products, "
            "categories, users, stores, organizations RESTART IDENTITY"
        )
        for org in ORGS:
            self.seed_org(org)
        # Orders are copied with explicit ids.
        self.conn.execute("SELECT setval('sales_orders_id_seq', (SELECT max(id) FROM sales_orders))")

    def seed_org(self, org: OrgSpec) -> None:
        created = self.at(self.start - timedelta(days=30), 600)
        org_id = self.insert("organizations", name=org.name, owner_name=org.users[0].name, created_at=created)
        for store in org.stores:
            store.id = self.insert(
                "stores",
                org_id=org_id,
                name=store.name,
                store_type=store.store_type,
                city=org.city,
                created_at=created,
            )
        users = {
            u.email: self.insert(
                "users",
                org_id=org_id,
                name=u.name,
                email=u.email,
                password_hash=hash_password(u.password),
                role=u.role,
                created_at=created,
            )
            for u in org.users
        }
        owner_id = users[org.users[0].email]
        categories = {name: self.insert("categories", org_id=org_id, name=name) for name in CATEGORIES}

        products: dict[str, dict] = {}
        for i, line in enumerate(org.products.strip().splitlines()):
            name, category, brand, size, cost, price, store_keys, popularity, reorder = line.split("|")
            # Distinct timestamps, so "latest added" has exactly one right answer.
            added = created + timedelta(minutes=i)
            if name == NEW_PRODUCT:
                added = self.at(self.today - timedelta(days=2), 480)
            product_id = self.insert(
                "products",
                org_id=org_id,
                name=name,
                sku=f"{category[:3].upper()}-{i + 1:03d}",
                category_id=categories[category],
                brand=brand,
                unit_size=size,
                cost_price=int(cost),
                reorder_level=int(reorder),
                is_age_restricted=category in AGE_RESTRICTED,
                created_at=added,
                created_by=owner_id,
            )
            products[name] = {
                "id": product_id,
                "price": int(price),
                "stores": store_keys,
                "added": added,
                "popularity": int(popularity),
                "reorder": int(reorder),
            }

        accounts = []
        for line in org.accounts.strip().splitlines():
            name, phone, kind, status, home = line.split("|")
            account_id = self.insert(
                "accounts",
                org_id=org_id,
                home_store_id=next(s.id for s in org.stores if s.key == home),
                customer_name=name,
                phone=phone,
                type=kind,
                status=int(status),
                owner_id=owner_id,
                created_at=created,
            )
            accounts.append({"id": account_id, "name": name, "type": kind, "home": home})

        for store in org.stores:
            self.seed_store(org_id, owner_id, store, products, accounts, users)

        for user in org.users:
            for key in user.store_keys:
                store_id = next(s.id for s in org.stores if s.key == key)
                # One user with a personal default pricebook: admin.multi sees Wholesale in Snacks.
                personal = user.email == "admin.multi@sharma.test" and key == "S"
                self.conn.execute(
                    "INSERT INTO user_store_access VALUES (%s, %s, "
                    "(SELECT id FROM pricebooks WHERE store_id = %s AND name = 'Wholesale' AND %s))",
                    (users[user.email], store_id, store_id, personal),
                )

        # There is no payment collection yet: balance = sum of confirmed credit bills.
        self.conn.execute(
            "UPDATE accounts a SET balance = COALESCE((SELECT sum(total_amount) FROM sales_orders o "
            "WHERE o.account_id = a.id AND o.payment_mode = 'credit' AND o.status = 'confirmed'), 0) "
            "WHERE org_id = %s",
            (org_id,),
        )
        self.summary.append(
            f"{org.name}: {len(org.stores)} stores, {len(users)} users, "
            f"{len(products)} products, {len(accounts)} customers"
        )

    def seed_store(
        self,
        org_id: int,
        owner_id: int,
        store: StoreSpec,
        products: dict[str, dict],
        accounts: list[dict],
        users: dict[str, int],
    ) -> None:
        sold_here = {n: p for n, p in products.items() if store.key in p["stores"]}
        prices: dict[str, dict[int, int]] = {}
        pricebook_ids: dict[str, int] = {}
        for book in ("Standard", "Wholesale", "Retail"):
            pricebook_ids[book] = self.insert(
                "pricebooks", org_id=org_id, store_id=store.id, name=book, is_default=book == "Standard"
            )
            prices[book] = {
                p["id"]: pricebook_prices(round(p["price"] * store.price_factor))[book] for p in sold_here.values()
            }
            self.copy(
                "pricebook_items",
                "org_id store_id pricebook_id product_id price",
                [(org_id, store.id, pricebook_ids[book], pid, price) for pid, price in prices[book].items()],
            )
        locations = [
            self.insert("locations", org_id=org_id, store_id=store.id, name=name, is_sale_location=i == 0)
            for i, name in enumerate(store.locations)
        ]

        orders = self.build_orders(store, sold_here, accounts)
        prefix = self.conn.execute("SELECT bill_prefix(%s)", (store.id,)).fetchone()[0]
        order_id = self.conn.execute("SELECT COALESCE(max(id), 0) FROM sales_orders").fetchone()[0]
        order_rows: list[tuple] = []
        item_rows: list[tuple] = []
        movement_rows: list[tuple] = []
        sold: dict[int, int] = defaultdict(int)
        for number, order in enumerate(orders, start=1):
            order_id += 1
            account, at = order["account"], order["at"]
            book = "Wholesale" if account and account["type"] == "wholesale" else "Standard"
            lines = [(products[n]["id"], qty, prices[book][products[n]["id"]]) for n, qty in order["lines"]]
            seller = users[self.rng.choice(store.sellers)]
            cancelled = order["status"] == "cancelled"
            bill_no = f"{prefix}-{number:06d}"
            order_rows.append(
                (
                    order_id,
                    org_id,
                    store.id,
                    account["id"] if account else None,
                    seller,
                    pricebook_ids[book],
                    at.date(),
                    order["status"],
                    at,
                    bill_no,
                    order["payment"],
                    sum(qty * price for _, qty, price in lines),
                    owner_id if cancelled else None,
                    "Entered by mistake" if cancelled else None,
                )
            )
            for pid, qty, price in lines:
                item_rows.append((org_id, store.id, order_id, pid, qty, price))
                base = (org_id, store.id, pid, locations[0])
                movement_rows.append((*base, -qty, "sale", f"Bill {bill_no}", at, seller))
                if cancelled:
                    back = at + timedelta(minutes=5)
                    movement_rows.append((*base, qty, "return", f"Cancelled {bill_no}", back, owner_id))
                else:
                    sold[pid] += qty

        # Opening purchase = what was sold since + what is there now, so movements add up to stock.
        inventory_rows = []
        for name, product in sold_here.items():
            pid = product["id"]
            if (store.key, name) in STOCK_OVERRIDES:
                stock = STOCK_OVERRIDES[store.key, name]
                if stock is None:
                    continue
            else:
                total = round(product["reorder"] * self.rng.uniform(1.4, 4)) + 2
                shelf = round(total * self.rng.uniform(0.4, 0.7))
                stock = (shelf, total - shelf)
            received = max(product["added"], self.at(self.start, 360))
            for i, quantity in enumerate(stock):
                inventory_rows.append((org_id, store.id, pid, locations[i], quantity))
                opening = quantity + (sold[pid] if i == 0 else 0)
                if opening:
                    base = (org_id, store.id, pid, locations[i])
                    movement_rows.append((*base, opening, "purchase", "Opening stock", received, owner_id))
        movement_rows.sort(key=lambda row: row[7])

        self.copy(
            "sales_orders",
            "id org_id store_id account_id created_by pricebook_id order_date status created_at "
            "bill_no payment_mode total_amount cancelled_by cancel_reason",
            order_rows,
        )
        self.copy("order_items", "org_id store_id order_id product_id quantity unit_price", item_rows)
        self.copy("inventory", "org_id store_id product_id location_id quantity", inventory_rows)
        self.copy(
            "inventory_movements",
            "org_id store_id product_id location_id change_qty reason note created_at created_by",
            movement_rows,
        )
        self.conn.execute("INSERT INTO bill_counters VALUES (%s, %s)", (store.id, len(orders)))

    def build_orders(self, store: StoreSpec, sold_here: dict[str, dict], accounts: list[dict]) -> list[dict]:
        rng = self.rng
        regular = [n for n, p in sold_here.items() if p["popularity"] > 0]
        weights = [sold_here[n]["popularity"] for n in regular]
        # Customers mostly buy at their home store.
        pool = [a for a in accounts if a["home"] == store.key] * 4 + accounts
        orders: list[dict] = []

        def add(days_ago: int, minutes: int, lines: list, account=None, payment="cash", status="confirmed"):
            at = self.at(self.today - timedelta(days=days_ago), minutes)
            if self.not_after and at > self.not_after:  # demo started early in the morning
                at = max(self.not_after - timedelta(minutes=len(orders) % 30 + 1), self.at(self.today, 0))
            orders.append({"at": at, "lines": lines, "account": account, "payment": payment, "status": status})

        for i in range(store.orders):
            is_today = i < MORNING_BILLS
            days_ago = 0 if is_today else rng.randint(1, DAYS - 1)
            minutes = rng.randint(7 * 60, 11 * 60) if is_today else rng.randint(8 * 60, 21 * 60)
            account = rng.choice(pool) if rng.random() < 0.5 else None
            factor = 3 if account and account["type"] == "wholesale" else 1
            names = dict.fromkeys(rng.choices(regular, weights, k=rng.randint(1, 6)))
            lines = [(n, rng.randint(1, store.max_qty) * factor) for n in names]
            # About 10% of all bills are on credit. Walk-ins cannot use it, so customers do so more.
            shares = [45, 26, 9, 20] if account else [55, 34, 11, 0]
            payment = rng.choices(["cash", "upi", "card", "credit"], shares)[0]
            status = "cancelled" if not is_today and rng.random() < 0.03 else "confirmed"
            add(days_ago, minutes, lines, account, payment, status)

        trap = TRAP_PRODUCTS[store.key]
        add(5, 700, [(trap, 5000)], status="cancelled")
        add(45, 700, [(trap, 900)], payment="upi")
        if store.key == "L":
            add(12, 1100, [(EXPENSIVE_PRODUCT, 1)], payment="card")
        if store.key == "D":
            add(1, 660, [(NEW_PRODUCT, 4)], payment="upi")
            add(0, 450, [(NEW_PRODUCT, 2)])
        if store.key == "S":  # a known customer with purchases this month, one of them on credit
            ramesh = next(a for a in accounts if a["name"] == "Ramesh Patil")
            add(4, 1080, [("Parle-G 250g", 4), ("Maggi Noodles 70g", 6)], ramesh, "credit")
            add(2, 1140, [("Coca-Cola 1L", 2), ("Haldiram Bhujia 200g", 3)], ramesh, "upi")
        return sorted(orders, key=lambda order: order["at"])


def connect(database: str | None = None) -> psycopg.Connection:
    settings = get_settings()
    url = settings.db_url(settings.postgres_superuser, settings.postgres_superpass)
    url = url.set(database=database or settings.postgres_db)
    return psycopg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False))


def create_database(name: str) -> None:
    """Separate databases for tests and evals, so they never touch demo data."""
    conn = connect("postgres")
    conn.autocommit = True
    with conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def apply_sql(conn: psycopg.Connection, *names: str) -> None:
    for name in names:
        conn.execute((DB_DIR / name).read_text(encoding="utf-8"))
    settings = get_settings()
    for user, password in (
        (settings.app_db_user, settings.app_db_pass),
        (settings.ai_db_user, settings.ai_db_pass),
    ):
        conn.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(user), sql.Literal(password)))


def print_summary(conn: psycopg.Connection, today: date, lines: list[str]) -> None:
    print(f"Seeded with today = {today}")
    for line in lines:
        print(" ", line)
    print(f"  {'store':<22}{'bills':>6}{'today':>7}{'revenue 30d':>13}{'low stock':>11}")
    rows = conn.execute(
        """
        SELECT s.name, count(*), count(*) FILTER (WHERE o.order_date = %(today)s),
               sum(o.total_amount) FILTER
                 (WHERE o.status = 'confirmed' AND o.order_date > %(today)s::date - 30),
               (SELECT count(*) FROM store_stock k WHERE k.store_id = s.id AND k.is_low_stock)
        FROM stores s JOIN sales_orders o ON o.store_id = s.id
        GROUP BY s.id, s.name ORDER BY s.id
        """,
        {"today": today},
    )
    for name, bills, bills_today, revenue, low in rows:
        print(f"  {name:<22}{bills:>6}{bills_today:>7}{revenue:>13,.0f}{low:>11}")


def seed(today: date, reset: bool = True, not_after: datetime | None = None, quiet: bool = False) -> None:
    with connect() as conn:
        if reset:
            apply_sql(conn, "01_schema.sql", "04_billing.sql", "02_security.sql")
        seeder = Seeder(conn, today, not_after)
        seeder.run()
        conn.execute("ANALYZE")
        if not quiet:
            print_summary(conn, today, seeder.summary)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop and recreate the schema first")
    parser.add_argument("--demo", action="store_true", help="use the real date as today")
    parser.add_argument("--migrate", action="store_true", help="apply 04_billing + 02_security, keep data")
    args = parser.parse_args()
    settings = get_settings()
    if args.migrate:
        with connect() as conn:
            apply_sql(conn, "04_billing.sql", "02_security.sql")
        print("Migration applied.")
    elif args.demo:
        now = datetime.now(ZoneInfo(settings.app_timezone))
        seed(now.date(), args.reset, not_after=now)
    else:
        seed(settings.seed_today, args.reset)


if __name__ == "__main__":
    main()
