ALTER TABLE retail.customers ADD COLUMN IF NOT EXISTS email TEXT;
UPDATE retail.customers
SET email = 'restored-' || customer_id || '@example.test'
WHERE email IS NULL;
ALTER TABLE retail.customers ALTER COLUMN email SET NOT NULL;
