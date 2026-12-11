-- Counter billing migration. Idempotent: adds billing to a database created before billing existed,
-- and changes nothing on a fresh one. Always run 02_security.sql after it (policies and AI views).

-- 'Sharma Dairy' in org 'Sharma Retail' -> 'DAI': first word of the store name that is not in the
-- organization name, else the first word. SECURITY DEFINER because it reads organizations.
CREATE OR REPLACE FUNCTION bill_prefix(p_store_id BIGINT) RETURNS TEXT
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT rpad(upper(left(w.clean, 3)), 3, 'X')
  FROM stores s
  JOIN organizations o ON o.id = s.org_id
  CROSS JOIN LATERAL regexp_split_to_table(s.name, '\s+') WITH ORDINALITY AS t(word, pos)
  CROSS JOIN LATERAL (SELECT regexp_replace(t.word, '[^A-Za-z0-9]', '', 'g') AS clean) w
  WHERE s.id = p_store_id AND w.clean <> ''
  ORDER BY (lower(t.word) = ANY (regexp_split_to_array(lower(o.name), '\s+'))), t.pos
  LIMIT 1
$$;

ALTER TABLE locations ADD COLUMN IF NOT EXISTS is_sale_location BOOLEAN NOT NULL DEFAULT false;
CREATE UNIQUE INDEX IF NOT EXISTS locations_one_sale_location
  ON locations (store_id) WHERE is_sale_location;
UPDATE locations l SET is_sale_location = true
WHERE l.id = (SELECT min(x.id) FROM locations x WHERE x.store_id = l.store_id)
  AND NOT EXISTS (SELECT 1 FROM locations x WHERE x.store_id = l.store_id AND x.is_sale_location);

ALTER TABLE sales_orders
  ADD COLUMN IF NOT EXISTS bill_no         TEXT,
  ADD COLUMN IF NOT EXISTS payment_mode    TEXT,
  ADD COLUMN IF NOT EXISTS total_amount    NUMERIC(12,2),
  ADD COLUMN IF NOT EXISTS cancelled_by    BIGINT REFERENCES users(id),
  ADD COLUMN IF NOT EXISTS cancel_reason   TEXT,
  ADD COLUMN IF NOT EXISTS idempotency_key TEXT;

CREATE TABLE IF NOT EXISTS bill_counters (
  store_id BIGINT PRIMARY KEY REFERENCES stores(id),
  last_no  BIGINT NOT NULL DEFAULT 0
);

-- Backfill orders that predate billing.
UPDATE sales_orders o SET bill_no = bill_prefix(o.store_id) || '-' || lpad(n.rn::text, 6, '0')
FROM (SELECT id, row_number() OVER (PARTITION BY store_id ORDER BY created_at, id) AS rn
      FROM sales_orders WHERE bill_no IS NULL) n
WHERE n.id = o.id AND o.bill_no IS NULL;
UPDATE sales_orders SET payment_mode = 'cash' WHERE payment_mode IS NULL;
UPDATE sales_orders o SET total_amount = COALESCE(
  (SELECT sum(i.quantity * i.unit_price) FROM order_items i WHERE i.order_id = o.id), 0)
WHERE total_amount IS NULL;

INSERT INTO bill_counters (store_id, last_no)
SELECT s.id, (SELECT count(*) FROM sales_orders o WHERE o.store_id = s.id) FROM stores s
ON CONFLICT (store_id) DO NOTHING;

ALTER TABLE sales_orders
  ALTER COLUMN bill_no SET NOT NULL,
  ALTER COLUMN payment_mode SET NOT NULL,
  ALTER COLUMN total_amount SET NOT NULL;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sales_orders_payment_mode_check') THEN
    ALTER TABLE sales_orders ADD CONSTRAINT sales_orders_payment_mode_check
      CHECK (payment_mode IN ('cash','upi','card','credit'));
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sales_orders_bill_no_key') THEN
    ALTER TABLE sales_orders ADD CONSTRAINT sales_orders_bill_no_key UNIQUE (store_id, bill_no);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sales_orders_idempotency_key') THEN
    ALTER TABLE sales_orders ADD CONSTRAINT sales_orders_idempotency_key
      UNIQUE (store_id, idempotency_key);
  END IF;
END $$;
