-- Roles, row level security and AI views. Idempotent. Run after 01_schema.sql and 04_billing.sql.
-- Login passwords are set by db/seed.py from .env, never here.

-- 1. Roles --------------------------------------------------------------------
-- app_rw       normal API
-- ai_readonly  login used only for AI-generated SQL. It owns no table privileges itself; the
--              executor switches to ai_role_admin or ai_role_staff, so a staff question cannot read
--              a money column even if sql_guard had a hole.
DO $$
DECLARE r TEXT;
BEGIN
  FOREACH r IN ARRAY ARRAY['app_rw','ai_readonly','ai_role_admin','ai_role_staff'] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('CREATE ROLE %I', r);
    END IF;
  END LOOP;
END $$;
ALTER ROLE app_rw        LOGIN   NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE ai_readonly   LOGIN   NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE ai_role_admin NOLOGIN NOSUPERUSER NOBYPASSRLS;
ALTER ROLE ai_role_staff NOLOGIN NOSUPERUSER NOBYPASSRLS;
GRANT ai_role_admin TO ai_readonly WITH INHERIT FALSE, SET TRUE;
GRANT ai_role_staff TO ai_readonly WITH INHERIT FALSE, SET TRUE;
ALTER ROLE ai_readonly SET statement_timeout = '5s';
ALTER ROLE ai_readonly SET default_transaction_read_only = on;

-- A SELECT can call set_config() and change app.org_id for itself. Take it away from everyone but
-- the API role. The AI executor uses the SET LOCAL statement, which needs no function.
--REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC;
--GRANT  EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) TO app_rw;

-- 2. Session context ----------------------------------------------------------
-- Unset context gives NULL or an empty array, so every policy fails closed.
CREATE OR REPLACE FUNCTION app_org_id() RETURNS BIGINT LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.org_id', true), '')::bigint $$;
CREATE OR REPLACE FUNCTION app_user_id() RETURNS BIGINT LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.user_id', true), '')::bigint $$;
CREATE OR REPLACE FUNCTION app_store_ids() RETURNS BIGINT[] LANGUAGE sql STABLE AS
$$ SELECT string_to_array(COALESCE(current_setting('app.store_ids', true), ''), ',')::bigint[] $$;
CREATE OR REPLACE FUNCTION app_today() RETURNS DATE LANGUAGE sql STABLE AS
$$ SELECT COALESCE(NULLIF(current_setting('app.today', true), '')::date, CURRENT_DATE) $$;

-- Lookups that must run before or outside the scope. API role only.
CREATE OR REPLACE FUNCTION auth_user_by_email(p_email TEXT)
RETURNS TABLE (id BIGINT, org_id BIGINT, name TEXT, role TEXT, password_hash TEXT, is_active BOOLEAN)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT u.id, u.org_id, u.name, u.role, u.password_hash, u.is_active
  FROM users u WHERE lower(u.email) = lower(p_email)
$$;

CREATE OR REPLACE FUNCTION auth_allowed_stores(p_user_id BIGINT)
RETURNS TABLE (id BIGINT, name TEXT, store_type TEXT, city TEXT, is_active BOOLEAN,
               default_pricebook_id BIGINT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT s.id, s.name, s.store_type, s.city, s.is_active, a.default_pricebook_id
  FROM users u
  JOIN stores s ON s.org_id = u.org_id
  LEFT JOIN user_store_access a ON a.user_id = u.id AND a.store_id = s.id
  WHERE u.id = p_user_id AND u.is_active AND (u.role = 'owner' OR a.user_id IS NOT NULL)
  ORDER BY s.id
$$;

-- Names only, so the assistant can say "no access" instead of "not found".
CREATE OR REPLACE FUNCTION auth_org_store_names(p_org_id BIGINT)
RETURNS TABLE (id BIGINT, name TEXT, store_type TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT s.id, s.name, s.store_type FROM stores s WHERE s.org_id = p_org_id ORDER BY s.id
$$;

-- Customers are shared by all stores, so an admin of one store also sees customers of the others.
-- Gives the name of their home store, which RLS on stores would hide. Own organization only.
CREATE OR REPLACE FUNCTION home_store_name(p_store_id BIGINT) RETURNS TEXT
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT s.name FROM stores s WHERE s.id = p_store_id AND s.org_id = app_org_id()
$$;
REVOKE EXECUTE ON FUNCTION home_store_name(BIGINT) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION home_store_name(BIGINT) TO ai_role_admin;

REVOKE EXECUTE ON FUNCTION auth_user_by_email(TEXT), auth_allowed_stores(BIGINT),
  auth_org_store_names(BIGINT), bill_prefix(BIGINT) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION auth_user_by_email(TEXT), auth_allowed_stores(BIGINT),
  auth_org_store_names(BIGINT), bill_prefix(BIGINT) TO app_rw;

-- 3. Row level security -------------------------------------------------------
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['organizations','stores','users','user_store_access','categories',
    'products','accounts','pricebooks','pricebook_items','locations','inventory',
    'inventory_movements','sales_orders','order_items','bill_counters','ai_chat_logs'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS scope ON %I', t);
  END LOOP;

  FOREACH t IN ARRAY ARRAY['users','categories','products','accounts'] LOOP
    EXECUTE format('CREATE POLICY scope ON %I USING (org_id = app_org_id())', t);
  END LOOP;

  FOREACH t IN ARRAY ARRAY['pricebooks','pricebook_items','locations','inventory',
    'inventory_movements','sales_orders','order_items'] LOOP
    EXECUTE format('CREATE POLICY scope ON %I USING
      (org_id = app_org_id() AND store_id = ANY (app_store_ids()))', t);
  END LOOP;
END $$;

-- In the assistant, staff see only the customers of their own stores. The API role is not limited:
-- the counter must find every customer by phone.
DROP POLICY IF EXISTS staff_home_store ON accounts;
CREATE POLICY staff_home_store ON accounts AS RESTRICTIVE FOR SELECT TO ai_role_staff
  USING (home_store_id = ANY (app_store_ids()));

CREATE POLICY scope ON organizations USING (id = app_org_id());
CREATE POLICY scope ON stores USING (org_id = app_org_id() AND id = ANY (app_store_ids()));
CREATE POLICY scope ON bill_counters USING (store_id = ANY (app_store_ids()));
CREATE POLICY scope ON user_store_access USING (
  store_id = ANY (app_store_ids()) AND user_id IN (SELECT u.id FROM users u WHERE u.org_id = app_org_id()));
CREATE POLICY scope ON ai_chat_logs USING (org_id = app_org_id() AND user_id = app_user_id());

-- The one definition of stock and low stock, used by the API and the assistant.
-- A product belongs to a store when the store has a price or an inventory row for it. Without that
-- rule milk would be "low stock" in the liquor store. No inventory row = quantity 0.
DROP SCHEMA IF EXISTS ai_admin CASCADE;
DROP SCHEMA IF EXISTS ai_staff CASCADE;
DROP VIEW IF EXISTS store_stock;
CREATE VIEW store_stock WITH (security_invoker = true) AS
  SELECT k.store_id, k.product_id, COALESCE(sum(i.quantity), 0)::integer AS quantity, p.reorder_level,
         COALESCE(sum(i.quantity), 0) < p.reorder_level AS is_low_stock
  FROM (SELECT store_id, product_id FROM pricebook_items
        UNION SELECT store_id, product_id FROM inventory) k
  JOIN products p ON p.id = k.product_id AND p.is_active
  LEFT JOIN inventory i ON i.store_id = k.store_id AND i.product_id = k.product_id
  GROUP BY k.store_id, k.product_id, p.reorder_level;

-- 4. API grants ---------------------------------------------------------------
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_rw, ai_readonly, ai_role_admin, ai_role_staff;
GRANT USAGE ON SCHEMA public TO app_rw, ai_role_admin, ai_role_staff;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO app_rw;
REVOKE INSERT, UPDATE ON organizations FROM app_rw;
REVOKE UPDATE ON order_items, inventory_movements FROM app_rw;
GRANT DELETE ON user_store_access TO app_rw;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_rw;

-- 5. AI views -----------------------------------------------------------------
-- security_invoker keeps RLS active for the querying role, which therefore also needs column
-- grants on the base tables. Those grants are per role and leave out the sensitive columns.
GRANT SELECT ON stores, categories, pricebooks, pricebook_items, locations, inventory,
  inventory_movements, store_stock TO ai_role_admin, ai_role_staff;
GRANT SELECT ON products, accounts, order_items TO ai_role_admin;
GRANT SELECT (id, org_id, name, sku, category_id, brand, unit_size, reorder_level,
  is_age_restricted, is_active, created_at, created_by) ON products TO ai_role_staff;
GRANT SELECT (id, org_id, home_store_id, customer_name, phone, type, status, created_at)
  ON accounts TO ai_role_staff;
GRANT SELECT (id, org_id, store_id, order_id, product_id, quantity) ON order_items TO ai_role_staff;
GRANT SELECT (id, org_id, store_id, account_id, created_by, pricebook_id, order_date, status,
  created_at, bill_no, payment_mode, total_amount, cancelled_by, cancel_reason)
  ON sales_orders TO ai_role_admin;
GRANT SELECT (id, org_id, store_id, account_id, created_by, pricebook_id, order_date, status,
  created_at, bill_no, payment_mode) ON sales_orders TO ai_role_staff;
GRANT SELECT (id, org_id, name, email, role, is_active, created_at) ON users TO ai_role_admin;
GRANT SELECT (id, org_id, name, role, is_active) ON users TO ai_role_staff;
GRANT SELECT (user_id, store_id) ON user_store_access TO ai_role_admin, ai_role_staff;

CREATE SCHEMA ai_admin;
CREATE SCHEMA ai_staff;

DO $$
DECLARE s TEXT;
BEGIN
  FOREACH s IN ARRAY ARRAY['ai_admin','ai_staff'] LOOP
    EXECUTE format($f$
      CREATE VIEW %1$I.stores WITH (security_invoker = true) AS
        SELECT id, name, store_type, city, is_active, created_at FROM public.stores;
      CREATE VIEW %1$I.categories WITH (security_invoker = true) AS
        SELECT id, name FROM public.categories;
      CREATE VIEW %1$I.pricebooks WITH (security_invoker = true) AS
        SELECT id, store_id, name, is_default FROM public.pricebooks;
      CREATE VIEW %1$I.pricebook_items WITH (security_invoker = true) AS
        SELECT id, store_id, pricebook_id, product_id, price, created_at FROM public.pricebook_items;
      CREATE VIEW %1$I.locations WITH (security_invoker = true) AS
        SELECT id, store_id, name, is_sale_location FROM public.locations;
      CREATE VIEW %1$I.inventory WITH (security_invoker = true) AS
        SELECT id, store_id, product_id, location_id, quantity, updated_at FROM public.inventory;
      CREATE VIEW %1$I.inventory_movements WITH (security_invoker = true) AS
        SELECT id, store_id, product_id, location_id, change_qty, reason, note, created_at, created_by
        FROM public.inventory_movements;
      CREATE VIEW %1$I.store_stock WITH (security_invoker = true) AS
        SELECT store_id, product_id, quantity, reorder_level, is_low_stock FROM public.store_stock;
      CREATE VIEW %1$I.store_team WITH (security_invoker = true) AS
        SELECT store_id, user_id FROM public.user_store_access;
    $f$, s);
  END LOOP;
END $$;

CREATE VIEW ai_admin.products WITH (security_invoker = true) AS
  SELECT id, name, sku, category_id, brand, unit_size, cost_price, reorder_level,
         is_age_restricted, is_active, created_at, created_by FROM public.products;
CREATE VIEW ai_staff.products WITH (security_invoker = true) AS
  SELECT id, name, sku, category_id, brand, unit_size, reorder_level,
         is_age_restricted, is_active, created_at, created_by FROM public.products;

CREATE VIEW ai_admin.accounts WITH (security_invoker = true) AS
  SELECT id, customer_name, home_store_name(home_store_id) AS home_store, phone, type, balance, status,
         owner_id AS created_by, created_at
  FROM public.accounts;
CREATE VIEW ai_staff.accounts WITH (security_invoker = true) AS
  SELECT a.id, a.customer_name, s.name AS home_store, a.phone, a.type, a.status, a.created_at
  FROM public.accounts a LEFT JOIN public.stores s ON s.id = a.home_store_id;

CREATE VIEW ai_admin.order_items WITH (security_invoker = true) AS
  SELECT id, store_id, order_id, product_id, quantity, unit_price FROM public.order_items;
CREATE VIEW ai_staff.order_items WITH (security_invoker = true) AS
  SELECT id, store_id, order_id, product_id, quantity FROM public.order_items;

CREATE VIEW ai_admin.sales_orders WITH (security_invoker = true) AS
  SELECT id, store_id, bill_no, account_id, created_by, pricebook_id, order_date, status,
         payment_mode, total_amount, cancelled_by, cancel_reason, created_at
  FROM public.sales_orders;
-- Staff may open their own bills and today's store bills. Older rows stay for quantity totals but
-- without the bill number and customer.
CREATE VIEW ai_staff.sales_orders WITH (security_invoker = true) AS
  SELECT id, store_id,
         CASE WHEN created_by = app_user_id() OR order_date = app_today() THEN bill_no END AS bill_no,
         CASE WHEN created_by = app_user_id() OR order_date = app_today() THEN account_id END AS account_id,
         created_by, pricebook_id, order_date, status, payment_mode, created_at
  FROM public.sales_orders;

CREATE VIEW ai_admin.users WITH (security_invoker = true) AS
  SELECT id, name, email, role, is_active, created_at FROM public.users;
CREATE VIEW ai_staff.users WITH (security_invoker = true) AS
  SELECT id, name, role, is_active FROM public.users;

GRANT USAGE ON SCHEMA ai_admin TO ai_role_admin;
GRANT USAGE ON SCHEMA ai_staff TO ai_role_staff;
GRANT SELECT ON ALL TABLES IN SCHEMA ai_admin TO ai_role_admin;
GRANT SELECT ON ALL TABLES IN SCHEMA ai_staff TO ai_role_staff;
