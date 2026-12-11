-- SuperMart AI schema. Drops and recreates every table: run only through `db/seed.py --reset`.
--
-- Foreign keys between tenant tables are composite (org_id, id) / (store_id, id).
-- Postgres FK checks bypass RLS, so a plain FK would let a row point at another tenant's data.

DROP SCHEMA IF EXISTS ai_admin CASCADE;
DROP SCHEMA IF EXISTS ai_staff CASCADE;
DROP VIEW IF EXISTS store_stock;
DROP TABLE IF EXISTS ai_chat_logs, bill_counters, order_items, sales_orders, inventory_movements,
  inventory, locations, pricebook_items, user_store_access, pricebooks, accounts, products,
  categories, users, stores, organizations CASCADE;

CREATE TABLE organizations (
  id         BIGSERIAL PRIMARY KEY,
  name       TEXT NOT NULL,
  owner_name TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE stores (
  id         BIGSERIAL PRIMARY KEY,
  org_id     BIGINT NOT NULL REFERENCES organizations(id),
  name       TEXT NOT NULL,
  store_type TEXT NOT NULL CHECK (store_type IN ('general','liquor','snacks','dairy','other')),
  city       TEXT NOT NULL,
  is_active  BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  UNIQUE (org_id, name)
);

CREATE TABLE users (
  id            BIGSERIAL PRIMARY KEY,
  org_id        BIGINT NOT NULL REFERENCES organizations(id),
  name          TEXT NOT NULL,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('owner','admin','staff')),
  is_active     BOOLEAN NOT NULL DEFAULT true,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (org_id, id)
);

-- Organization level ---------------------------------------------------------

CREATE TABLE categories (
  id     BIGSERIAL PRIMARY KEY,
  org_id BIGINT NOT NULL REFERENCES organizations(id),
  name   TEXT NOT NULL,
  UNIQUE (org_id, id),
  UNIQUE (org_id, name)
);

CREATE TABLE products (
  id                BIGSERIAL PRIMARY KEY,
  org_id            BIGINT NOT NULL REFERENCES organizations(id),
  name              TEXT NOT NULL,
  sku               TEXT NOT NULL,
  category_id       BIGINT NOT NULL,
  brand             TEXT NOT NULL DEFAULT '',
  unit_size         TEXT NOT NULL DEFAULT '',
  cost_price        NUMERIC(12,2) NOT NULL CHECK (cost_price >= 0),
  reorder_level     INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
  is_age_restricted BOOLEAN NOT NULL DEFAULT false,
  is_active         BOOLEAN NOT NULL DEFAULT true,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_by        BIGINT NOT NULL,
  UNIQUE (org_id, id),
  UNIQUE (org_id, sku),
  FOREIGN KEY (org_id, category_id) REFERENCES categories (org_id, id),
  FOREIGN KEY (org_id, created_by) REFERENCES users (org_id, id)
);

CREATE TABLE accounts (
  id            BIGSERIAL PRIMARY KEY,
  org_id        BIGINT NOT NULL REFERENCES organizations(id),
  home_store_id BIGINT,
  customer_name TEXT NOT NULL,
  phone         TEXT NOT NULL,
  type          TEXT NOT NULL CHECK (type IN ('retail','wholesale')),
  balance       NUMERIC(12,2) NOT NULL DEFAULT 0,
  status        SMALLINT NOT NULL DEFAULT 1 CHECK (status IN (1,2)),
  owner_id      BIGINT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (org_id, id),
  UNIQUE (org_id, phone),
  FOREIGN KEY (org_id, home_store_id) REFERENCES stores (org_id, id),
  FOREIGN KEY (org_id, owner_id) REFERENCES users (org_id, id)
);
COMMENT ON COLUMN accounts.status IS '1 = active, 2 = blocked';

-- Store level ----------------------------------------------------------------

CREATE TABLE pricebooks (
  id         BIGSERIAL PRIMARY KEY,
  org_id     BIGINT NOT NULL,
  store_id   BIGINT NOT NULL,
  name       TEXT NOT NULL,
  is_default BOOLEAN NOT NULL DEFAULT false,
  UNIQUE (store_id, id),
  UNIQUE (store_id, name),
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id)
);
CREATE UNIQUE INDEX pricebooks_one_default ON pricebooks (store_id) WHERE is_default;

CREATE TABLE user_store_access (
  user_id              BIGINT NOT NULL REFERENCES users(id),
  store_id             BIGINT NOT NULL REFERENCES stores(id),
  default_pricebook_id BIGINT,
  PRIMARY KEY (user_id, store_id),
  FOREIGN KEY (store_id, default_pricebook_id) REFERENCES pricebooks (store_id, id)
);

CREATE TABLE pricebook_items (
  id           BIGSERIAL PRIMARY KEY,
  org_id       BIGINT NOT NULL,
  store_id     BIGINT NOT NULL,
  pricebook_id BIGINT NOT NULL,
  product_id   BIGINT NOT NULL,
  price        NUMERIC(12,2) NOT NULL CHECK (price > 0),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (pricebook_id, product_id),
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id),
  FOREIGN KEY (store_id, pricebook_id) REFERENCES pricebooks (store_id, id),
  FOREIGN KEY (org_id, product_id) REFERENCES products (org_id, id)
);

CREATE TABLE locations (
  id               BIGSERIAL PRIMARY KEY,
  org_id           BIGINT NOT NULL,
  store_id         BIGINT NOT NULL,
  name             TEXT NOT NULL,
  is_sale_location BOOLEAN NOT NULL DEFAULT false,
  UNIQUE (store_id, id),
  UNIQUE (store_id, name),
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id)
);
CREATE UNIQUE INDEX locations_one_sale_location ON locations (store_id) WHERE is_sale_location;

CREATE TABLE inventory (
  id          BIGSERIAL PRIMARY KEY,
  org_id      BIGINT NOT NULL,
  store_id    BIGINT NOT NULL,
  product_id  BIGINT NOT NULL,
  location_id BIGINT NOT NULL,
  quantity    INTEGER NOT NULL DEFAULT 0,
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (product_id, location_id),
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id),
  FOREIGN KEY (store_id, location_id) REFERENCES locations (store_id, id),
  FOREIGN KEY (org_id, product_id) REFERENCES products (org_id, id)
);

CREATE TABLE inventory_movements (
  id          BIGSERIAL PRIMARY KEY,
  org_id      BIGINT NOT NULL,
  store_id    BIGINT NOT NULL,
  product_id  BIGINT NOT NULL,
  location_id BIGINT NOT NULL,
  change_qty  INTEGER NOT NULL CHECK (change_qty <> 0),
  reason      TEXT NOT NULL CHECK (reason IN
    ('purchase','sale','adjustment','return','damage','transfer_in','transfer_out')),
  note        TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_by  BIGINT NOT NULL,
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id),
  FOREIGN KEY (store_id, location_id) REFERENCES locations (store_id, id),
  FOREIGN KEY (org_id, product_id) REFERENCES products (org_id, id),
  FOREIGN KEY (org_id, created_by) REFERENCES users (org_id, id)
);

CREATE TABLE sales_orders (
  id              BIGSERIAL PRIMARY KEY,
  org_id          BIGINT NOT NULL,
  store_id        BIGINT NOT NULL,
  account_id      BIGINT,
  created_by      BIGINT NOT NULL,
  pricebook_id    BIGINT NOT NULL,
  order_date      DATE NOT NULL,
  status          TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed','cancelled')),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  bill_no         TEXT NOT NULL,
  payment_mode    TEXT NOT NULL CONSTRAINT sales_orders_payment_mode_check
                  CHECK (payment_mode IN ('cash','upi','card','credit')),
  total_amount    NUMERIC(12,2) NOT NULL,
  cancelled_by    BIGINT REFERENCES users(id),
  cancel_reason   TEXT,
  idempotency_key TEXT,
  UNIQUE (store_id, id),
  CONSTRAINT sales_orders_bill_no_key UNIQUE (store_id, bill_no),
  CONSTRAINT sales_orders_idempotency_key UNIQUE (store_id, idempotency_key),
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id),
  FOREIGN KEY (org_id, account_id) REFERENCES accounts (org_id, id),
  FOREIGN KEY (org_id, created_by) REFERENCES users (org_id, id),
  FOREIGN KEY (store_id, pricebook_id) REFERENCES pricebooks (store_id, id)
);

CREATE TABLE order_items (
  id         BIGSERIAL PRIMARY KEY,
  org_id     BIGINT NOT NULL,
  store_id   BIGINT NOT NULL,
  order_id   BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  quantity   INTEGER NOT NULL CHECK (quantity > 0),
  unit_price NUMERIC(12,2) NOT NULL,
  FOREIGN KEY (org_id, store_id) REFERENCES stores (org_id, id),
  FOREIGN KEY (store_id, order_id) REFERENCES sales_orders (store_id, id),
  FOREIGN KEY (org_id, product_id) REFERENCES products (org_id, id)
);

CREATE TABLE bill_counters (
  store_id BIGINT PRIMARY KEY REFERENCES stores(id),
  last_no  BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE ai_chat_logs (
  id               BIGSERIAL PRIMARY KEY,
  org_id           BIGINT NOT NULL,
  user_id          BIGINT NOT NULL,
  active_store_ids BIGINT[] NOT NULL,
  thread_id        TEXT NOT NULL,
  question         TEXT NOT NULL,
  intent           TEXT,
  route_score      REAL,
  tables           TEXT[],
  generated_sql    TEXT,
  final_sql        TEXT,
  row_count        INTEGER,
  answer           TEXT,
  latency_ms       INTEGER,
  error            TEXT,
  feedback         SMALLINT CHECK (feedback IN (1,-1)),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (org_id, user_id) REFERENCES users (org_id, id)
);

-- Indexes. Composite unique keys above already cover lookups that start with org_id or store_id
-- on stores, categories, pricebooks and locations.
CREATE INDEX users_org ON users (org_id);
CREATE INDEX usa_store ON user_store_access (store_id);
CREATE INDEX products_org_name ON products (org_id, lower(name));
CREATE INDEX products_category ON products (category_id);
CREATE INDEX accounts_home_store ON accounts (home_store_id);
CREATE INDEX pricebooks_org ON pricebooks (org_id);
CREATE INDEX pricebook_items_org ON pricebook_items (org_id);
CREATE INDEX pricebook_items_store_product ON pricebook_items (store_id, product_id);
CREATE INDEX pricebook_items_product ON pricebook_items (product_id);
CREATE INDEX locations_org ON locations (org_id);
CREATE INDEX inventory_org ON inventory (org_id);
CREATE INDEX inventory_store_product ON inventory (store_id, product_id);
CREATE INDEX inventory_location ON inventory (location_id);
CREATE INDEX movements_org ON inventory_movements (org_id);
CREATE INDEX movements_store_product ON inventory_movements (store_id, product_id, created_at DESC);
CREATE INDEX movements_product ON inventory_movements (product_id);
CREATE INDEX orders_org ON sales_orders (org_id);
CREATE INDEX orders_store_date ON sales_orders (store_id, order_date);
CREATE INDEX orders_account ON sales_orders (account_id);
CREATE INDEX orders_created_by ON sales_orders (created_by);
CREATE INDEX order_items_org ON order_items (org_id);
CREATE INDEX order_items_store ON order_items (store_id);
CREATE INDEX order_items_order ON order_items (order_id);
CREATE INDEX order_items_product ON order_items (product_id);
CREATE INDEX chat_logs_org_user ON ai_chat_logs (org_id, user_id, created_at DESC);
