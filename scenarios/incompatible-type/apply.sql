ALTER TABLE retail.orders
ALTER COLUMN order_status TYPE INTEGER
USING CASE order_status
    WHEN 'pending' THEN 1
    WHEN 'processing' THEN 2
    WHEN 'shipped' THEN 3
    WHEN 'cancelled' THEN 4
END;
