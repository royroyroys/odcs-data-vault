ALTER TABLE retail.orders
ALTER COLUMN order_status TYPE TEXT
USING CASE order_status
    WHEN 1 THEN 'pending'
    WHEN 2 THEN 'processing'
    WHEN 3 THEN 'shipped'
    WHEN 4 THEN 'cancelled'
END;
