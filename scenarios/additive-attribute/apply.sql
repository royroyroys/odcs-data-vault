ALTER TABLE retail.customers ADD COLUMN loyalty_tier TEXT NULL;
UPDATE retail.customers SET loyalty_tier = 'silver' WHERE customer_id = 1001;
